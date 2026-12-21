#!/usr/bin/env python3
"""
RattleVC — Automated Rattle (.rt) Parser, SSA/MIR Lowerer & Z3 BV64 Verification Condition Generator.

Parses a core systems subset of Rattle `.rt` functions:
    #[total]
    pub fn name(a: u64, b: u64) -> u64
        requires { ... }
        ensures { ... }
    {
        let x = ...;
        if cond { ... } else { ... }
    }

Automatically:
  1. Tokenizes & parses `.rt` into a typed AST (no eval).
  2. Lowers the function body into SSA MIR instructions.
  3. Emits implicit MIR safety obligations (u64 add overflow, sub underflow, mul overflow, div/mod by zero)
     plus every explicit `ensures` postcondition.
  4. Discharges each obligation universally over ALL 2^64 unsigned 64-bit integers using Z3 BV64,
     returning `UNSAT (PROVED)` or `SAT (COUNTEREXAMPLE)` with exact 64-bit witness values.
"""

from dataclasses import dataclass
import re
import time
from typing import Any, Dict, List, Optional, Tuple
import z3


# --- 1. Lexer ---

TOKEN_SPEC = [
    ("COMMENT", r"//[^\n]*"),
    ("WS", r"\s+"),
    ("ARROW", r"->"),
    ("OP2", r"<=|>=|==|!=|&&|\|\||<<|>>"),
    ("UNI_OP", r"≡|≢|≤|≥"),
    ("NUMBER", r"0x[0-9a-fA-F]+|\d+"),
    ("IDENT", r"[A-Za-z_][A-Za-z0-9_]*"),
    ("SYM", r"[{}()\[\],;:+\-*/%&|<>=!#]"),
]
TOKEN_RE = re.compile("|".join(f"(?P<{n}>{p})" for n, p in TOKEN_SPEC))


@dataclass
class Token:
    kind: str
    value: str


def tokenize(src: str) -> List[Token]:
    tokens: List[Token] = []
    pos = 0
    while pos < len(src):
        m = TOKEN_RE.match(src, pos)
        if not m:
            raise SyntaxError(f"Unexpected character at offset {pos}: {src[pos:pos+12]!r}")
        kind = m.lastgroup
        val = m.group()
        pos = m.end()
        if kind in ("WS", "COMMENT"):
            continue
        # Normalize AnTT Unicode operators to standard operators
        if kind == "UNI_OP":
            val = {"≡": "==", "≢": "!=", "≤": "<=", "≥": ">="}[val]
            kind = "OP2"
        tokens.append(Token(kind, val))
    return tokens


# --- 2. Recursive-Descent Parser ---

class Parser:
    def __init__(self, tokens: List[Token]):
        self.toks = tokens
        self.i = 0

    def peek(self, offset: int = 0) -> Optional[Token]:
        idx = self.i + offset
        return self.toks[idx] if idx < len(self.toks) else None

    def eat(self, expected_val: Optional[str] = None) -> Token:
        t = self.peek()
        if t is None:
            raise SyntaxError(f"Unexpected EOF (expected {expected_val})")
        if expected_val is not None and t.value != expected_val:
            raise SyntaxError(f"Expected {expected_val!r}, got {t.value!r}")
        self.i += 1
        return t

    def match(self, val: str) -> bool:
        t = self.peek()
        if t is not None and t.value == val:
            self.i += 1
            return True
        return False

    def parse_function(self) -> Dict[str, Any]:
        # Skip optional attributes like #[total] or #![targets(...)]
        while self.peek() and self.peek().value == "#":
            self.eat("#")
            self.match("!")
            self.eat("[")
            depth = 1
            while depth > 0:
                t = self.eat()
                if t.value == "[":
                    depth += 1
                elif t.value == "]":
                    depth -= 1

        self.match("pub")
        self.eat("fn")
        name = self.eat().value
        self.eat("(")
        params: List[Tuple[str, str]] = []
        while self.peek() and self.peek().value != ")":
            pname = self.eat().value
            self.eat(":")
            ptype = self.eat().value
            params.append((pname, ptype))
            self.match(",")
        self.eat(")")
        ret_type = "u64"
        if self.match("->"):
            ret_type = self.eat().value

        requires: List[Tuple[str, Any]] = []
        ensures: List[Tuple[str, Any]] = []
        while self.peek() and self.peek().value in ("requires", "ensures"):
            clause_kind = self.eat().value
            label = ""
            if self.peek() and self.peek().kind == "IDENT":
                label = self.eat().value
            self.eat("{")
            expr = self.parse_expr()
            self.eat("}")
            if clause_kind == "requires":
                requires.append((label or f"req_{len(requires)}", expr))
            else:
                ensures.append((label or f"ens_{len(ensures)}", expr))

        body = self.parse_block()
        return {
            "name": name,
            "params": params,
            "ret_type": ret_type,
            "requires": requires,
            "ensures": ensures,
            "body": body,
        }

    def parse_block(self) -> Dict[str, Any]:
        self.eat("{")
        stmts = []
        tail_expr = None
        while self.peek() and self.peek().value != "}":
            if self.peek().value == "let":
                self.eat("let")
                self.match("mut")
                var = self.eat().value
                if self.match(":"):
                    self.eat()  # type annotation
                self.eat("=")
                val = self.parse_expr()
                self.eat(";")
                stmts.append(("let", var, val))
            else:
                expr = self.parse_expr()
                if self.match(";"):
                    stmts.append(("expr", expr))
                else:
                    tail_expr = expr
                    break
        self.eat("}")
        return {"kind": "block", "stmts": stmts, "tail": tail_expr}

    def parse_expr(self) -> Any:
        if self.peek() and self.peek().value == "if":
            self.eat("if")
            cond = self.parse_or()
            then_blk = self.parse_block()
            self.eat("else")
            if self.peek() and self.peek().value == "if":
                else_blk = {"kind": "block", "stmts": [], "tail": self.parse_expr()}
            else:
                else_blk = self.parse_block()
            return ("if", cond, then_blk, else_blk)
        return self.parse_or()

    def parse_or(self):
        left = self.parse_and()
        while self.match("||"):
            left = ("bin", "||", left, self.parse_and())
        return left

    def parse_and(self):
        left = self.parse_cmp()
        while self.match("&&"):
            left = ("bin", "&&", left, self.parse_cmp())
        return left

    def parse_cmp(self):
        left = self.parse_bit()
        while self.peek() and self.peek().value in ("==", "!=", "<", "<=", ">", ">="):
            op = self.eat().value
            left = ("bin", op, left, self.parse_bit())
        return left

    def parse_bit(self):
        left = self.parse_shift()
        while self.peek() and self.peek().value in ("&", "|"):
            op = self.eat().value
            left = ("bin", op, left, self.parse_shift())
        return left

    def parse_shift(self):
        left = self.parse_add()
        while self.peek() and self.peek().value in ("<<", ">>"):
            op = self.eat().value
            left = ("bin", op, left, self.parse_add())
        return left

    def parse_add(self):
        left = self.parse_mul()
        while self.peek() and self.peek().value in ("+", "-"):
            op = self.eat().value
            left = ("bin", op, left, self.parse_mul())
        return left

    def parse_mul(self):
        left = self.parse_unary()
        while self.peek() and self.peek().value in ("*", "/", "%"):
            op = self.eat().value
            left = ("bin", op, left, self.parse_unary())
        return left

    def parse_unary(self):
        if self.match("!"):
            return ("un", "!", self.parse_unary())
        return self.parse_atom()

    def parse_atom(self):
        t = self.peek()
        if t is None:
            raise SyntaxError("Unexpected EOF in expression")
        if self.match("("):
            e = self.parse_expr()
            self.eat(")")
            return e
        if t.kind == "NUMBER":
            self.eat()
            return ("num", int(t.value, 0))
        if t.kind == "IDENT":
            self.eat()
            if t.value == "true":
                return ("bool", True)
            if t.value == "false":
                return ("bool", False)
            return ("var", t.value)
        raise SyntaxError(f"Unexpected token {t.value!r}")


# --- 3. SSA MIR Lowerer & Z3 BV64 VCGen ---

class VCGen:
    def __init__(self):
        self.mir: List[str] = []
        self.obligations: List[Tuple[str, Any, Any]] = []  # (name, path_cond, safety_prop)
        self.tmp_counter = 0

    def fresh(self, prefix: str = "_t") -> str:
        self.tmp_counter += 1
        return f"{prefix}{self.tmp_counter}"

    def lower_expr(self, expr: Any, env: Dict[str, Any], path_cond: Any, *, check_safety: bool) -> Any:
        kind = expr[0]
        if kind == "num":
            return z3.BitVecVal(expr[1], 64)
        if kind == "bool":
            return z3.BoolVal(expr[1])
        if kind == "var":
            if expr[1] not in env:
                raise NameError(f"Undefined variable: {expr[1]}")
            return env[expr[1]]
        if kind == "un":
            v = self.lower_expr(expr[2], env, path_cond, check_safety=check_safety)
            return z3.Not(v)
        if kind == "if":
            cond_z3 = self.lower_expr(expr[1], env, path_cond, check_safety=check_safety)
            t_val = self.lower_block(expr[2], dict(env), z3.And(path_cond, cond_z3), check_safety=check_safety)
            e_val = self.lower_block(expr[3], dict(env), z3.And(path_cond, z3.Not(cond_z3)), check_safety=check_safety)
            tmp = self.fresh("phi")
            self.mir.append(f"{tmp} = select({cond_z3}, then_val, else_val)")
            return z3.If(cond_z3, t_val, e_val)
        if kind == "bin":
            op, l_ast, r_ast = expr[1], expr[2], expr[3]
            lv = self.lower_expr(l_ast, env, path_cond, check_safety=check_safety)
            rv = self.lower_expr(r_ast, env, path_cond, check_safety=check_safety)
            if op == "&&":
                return z3.And(lv, rv)
            if op == "||":
                return z3.Or(lv, rv)
            if op == "==":
                return lv == rv
            if op == "!=":
                return lv != rv
            if op == "<":
                return z3.ULT(lv, rv)
            if op == "<=":
                return z3.ULE(lv, rv)
            if op == ">":
                return z3.UGT(lv, rv)
            if op == ">=":
                return z3.UGE(lv, rv)
            if op == "&":
                return lv & rv
            if op == "|":
                return lv | rv
            if op == "<<":
                if check_safety:
                    self.obligations.append(("MIR_SHL_BOUNDS", path_cond, z3.ULT(rv, 64)))
                return lv << rv
            if op == ">>":
                if check_safety:
                    self.obligations.append(("MIR_SHR_BOUNDS", path_cond, z3.ULT(rv, 64)))
                return z3.LShR(lv, rv)
            if op == "+":
                res = lv + rv
                if check_safety:
                    # Unsigned 64-bit overflow iff (lv + rv) < lv
                    self.obligations.append(("MIR_ADD_OVERFLOW", path_cond, z3.UGE(res, lv)))
                    tmp = self.fresh("add")
                    self.mir.append(f"{tmp} = checked_add_u64({lv}, {rv})")
                return res
            if op == "-":
                if check_safety:
                    self.obligations.append(("MIR_SUB_UNDERFLOW", path_cond, z3.UGE(lv, rv)))
                    tmp = self.fresh("sub")
                    self.mir.append(f"{tmp} = checked_sub_u64({lv}, {rv})")
                return lv - rv
            if op == "*":
                res = lv * rv
                if check_safety:
                    wide = z3.ZeroExt(64, lv) * z3.ZeroExt(64, rv)
                    self.obligations.append(("MIR_MUL_OVERFLOW", path_cond, z3.ULE(wide, (1 << 64) - 1)))
                    tmp = self.fresh("mul")
                    self.mir.append(f"{tmp} = checked_mul_u64({lv}, {rv})")
                return res
            if op in ("/", "%"):
                if check_safety:
                    self.obligations.append(("MIR_DIV_BY_ZERO", path_cond, rv != 0))
                    tmp = self.fresh("div" if op == "/" else "rem")
                    self.mir.append(f"{tmp} = checked_{'div' if op == '/' else 'rem'}_u64({lv}, {rv})")
                return z3.UDiv(lv, rv) if op == "/" else z3.URem(lv, rv)
        raise ValueError(f"Unsupported AST node: {expr}")

    def lower_block(self, blk: Dict[str, Any], env: Dict[str, Any], path_cond: Any, *, check_safety: bool) -> Any:
        for stmt in blk["stmts"]:
            if stmt[0] == "let":
                _, var, val_ast = stmt
                val = self.lower_expr(val_ast, env, path_cond, check_safety=check_safety)
                env[var] = val
                self.mir.append(f"let {var} = {val}")
        if blk["tail"] is None:
            raise ValueError("Block must end with a return expression")
        return self.lower_expr(blk["tail"], env, path_cond, check_safety=check_safety)


def verify_rattle_function(src: str) -> Dict[str, Any]:
    t0 = time.perf_counter()
    tokens = tokenize(src)
    fn = Parser(tokens).parse_function()

    vc = VCGen()
    param_vars: Dict[str, Any] = {}
    for pname, _ptype in fn["params"]:
        param_vars[pname] = z3.BitVec(pname, 64)

    # Lower requires (in mathematical/no-safety-obligation spec mode, or exact BV64)
    req_conds = []
    for _lbl, req_ast in fn["requires"]:
        req_conds.append(vc.lower_expr(req_ast, dict(param_vars), z3.BoolVal(True), check_safety=False))
    precondition = z3.And(*req_conds) if req_conds else z3.BoolVal(True)

    # Lower body into SSA MIR & collect all implicit safety obligations
    result_z3 = vc.lower_block(fn["body"], dict(param_vars), z3.BoolVal(True), check_safety=True)
    vc.mir.append(f"return {result_z3}")

    # Lower explicit ensures clauses with `result` bound
    ens_env = dict(param_vars)
    ens_env["result"] = result_z3
    for lbl, ens_ast in fn["ensures"]:
        ens_prop = vc.lower_expr(ens_ast, ens_env, z3.BoolVal(True), check_safety=False)
        vc.obligations.append((f"ENSURES:{lbl}", z3.BoolVal(True), ens_prop))

    # Solve every single obligation universally over ALL 2^64 inputs
    obligation_results = []
    all_proved = True
    for idx, (ob_name, path_cond, prop) in enumerate(vc.obligations, 1):
        s = z3.Solver()
        s.add(precondition)
        s.add(path_cond)
        s.add(z3.Not(prop))
        res = s.check()
        if res == z3.unsat:
            obligation_results.append({
                "id": idx,
                "obligation": ob_name,
                "status": "PROVED (∀ 2^64)",
                "proved": True,
                "counterexample": None,
            })
        else:
            all_proved = False
            ce = None
            if res == z3.sat:
                m = s.model()
                ce = {k: str(m.evaluate(v, model_completion=True)) for k, v in param_vars.items()}
                ce["result"] = str(m.evaluate(result_z3, model_completion=True))
            obligation_results.append({
                "id": idx,
                "obligation": ob_name,
                "status": "REFUTED (COUNTEREXAMPLE)",
                "proved": False,
                "counterexample": ce,
            })

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    return {
        "function": fn["name"],
        "params": [p[0] for p in fn["params"]],
        "verdict": "PROVED" if all_proved else "REFUTED",
        "obligations_total": len(obligation_results),
        "obligations_proved": sum(1 for o in obligation_results if o["proved"]),
        "duration_ms": elapsed_ms,
        "mir": vc.mir[:24],
        "obligations": obligation_results,
    }


if __name__ == "__main__":
    sample = """
    #[total]
    pub fn ringbuf_tail(cap: u64, head: u64, len: u64) -> u64
        requires { cap > 0 && head < cap && len < cap }
        ensures in_bounds { result < cap }
    {
        if head < cap - len {
            head + len
        } else {
            head - (cap - len)
        }
    }
    """
    import json
    print(json.dumps(verify_rattle_function(sample), indent=2))
