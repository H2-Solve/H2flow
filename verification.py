import io
import json
import keyword
import re
import tokenize
from pathlib import Path
from langchain_ollama import ChatOllama
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.messages import SystemMessage, HumanMessage
import sympy as sp
from sympy.parsing.sympy_parser import (
    parse_expr,
    standard_transformations,
    implicit_multiplication_application,
    convert_xor
)

# LLM for extracting the math problem intent in JSON
extractor_llm = ChatOllama(
    model="gemma3:4b",
    temperature=0,
    format="json", # Forces valid JSON output
    num_ctx=8192, # same as RAG/main.py solver_llm; a different size makes Ollama reload the model
    num_predict=1024,
    client_kwargs={"timeout": 300}
)

# Configures SymPy parser to handle '3x' or 'x^2' if the LLM slips up
transformations = standard_transformations + (
    implicit_multiplication_application,
    convert_xor
)

# SymPy's parse_expr runs its input as Python code, and the input comes from an LLM that read the
# user's question. So only these names exist, and strings and attribute access are refused. Nothing
# here may return text: SymPy functions run any text they are given as code.
MAX_EXPRESSION_LENGTH = 1000
_FUNCTIONS = """
    sin cos tan cot sec csc asin acos atan atan2 acot asec acsc sinh cosh tanh coth sech csch
    asinh acosh atanh acoth asech acsch sinc exp log ln sqrt cbrt root Abs sign floor ceiling
    Max Min Mod gcd lcm factorial factorial2 binomial gamma erf erfc LambertW Heaviside DiracDelta
    re im arg conjugate Rational Integer Float Symbol Function Add Mul Pow Tuple Matrix
    Eq Ne Lt Le Gt Ge And Or Not Piecewise Interval Union FiniteSet
    diff integrate limit summation product Derivative Integral Limit Sum Product
    simplify expand factor cancel together apart trigsimp solve
    pi E I oo zoo nan true false
""".split()
_MATH_NAMES = {name: getattr(sp, name) for name in _FUNCTIONS}
_MATH_NAMES.update({"__builtins__": {}, "abs": sp.Abs, "max": sp.Max, "min": sp.Min, "pow": sp.Pow,
                    "arcsin": sp.asin, "arccos": sp.acos, "arctan": sp.atan})
_BLOCKED_CHARACTERS = re.compile(r"""__|["'`\\;@:{}]""")


def _is_plain_math(text: str) -> bool:
    if len(text) > MAX_EXPRESSION_LENGTH or _BLOCKED_CHARACTERS.search(text):
        return False
    tokens = list(tokenize.generate_tokens(io.StringIO(text.strip()).readline))
    return not any(token.string == "." or keyword.iskeyword(token.string)
                   and token.string not in ("True", "False", "None", "and", "or", "not") for token in tokens)


def safe_parse(expr_str: str, local_dict: dict | None = None):
    """Parses a math string into a SymPy expression. Raises ValueError for anything but plain math."""
    if expr_str is None:
        return None
    if not _is_plain_math(expr_str):
        raise ValueError("not a plain math expression")
    base_locals = {"oo": sp.oo, "pi": sp.pi, "e": sp.E, "E": sp.E}
    if local_dict:
        base_locals.update(local_dict)
    return parse_expr(expr_str.strip(), local_dict=base_locals,
                      global_dict=dict(_MATH_NAMES), transformations=transformations)


def extract_math_intent(
    question: str,
    prompt_path: str | None = None,
) -> dict:
    """Uses the LLM to convert a natural language math question into JSON."""
    path = Path(prompt_path) if prompt_path else Path(__file__).with_name(
        "intent_extraction_prompt.txt"
    )
    system_prompt = path.read_text(encoding="utf-8")
    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=f"Question:\n{question}")
    ]
    intent_response = extractor_llm.invoke(messages)
    return json.loads(str(intent_response.content))


def solve_with_sympy(intent: dict):
    """Executes the symbolic calculation in SymPy based on the extracted JSON intent."""
    op = intent.get("operation", "unsupported")
    expr_str = intent.get("expression")
    var_str = intent.get("variable") or "x"

    if op in ("unsupported", "none") or not expr_str:
        return None

    var = sp.Symbol(var_str)
    local_vars = {var_str: var}
    if op == "solve" and expr_str.count("=") == 1 and not any(s in expr_str for s in ("<=", ">=", "!=")):
        left, right = expr_str.split("=")  # solve wants an expression equal to 0
        expr = safe_parse(left, local_vars) - safe_parse(right, local_vars)
    else:
        expr = safe_parse(expr_str, local_vars)

    if op == "derivative":
        order = int(intent.get("order") or 1)
        result = sp.diff(expr, var, order)
        if intent.get("evaluation_point") is not None:
            eval_pt = safe_parse(str(intent["evaluation_point"]), local_vars)
            result = result.subs(var, eval_pt)
        return sp.simplify(result)

    elif op == "integral":
        lower = intent.get("lower_bound")
        upper = intent.get("upper_bound")
        if lower is not None and upper is not None:
            low_val = safe_parse(str(lower), local_vars)
            up_val = safe_parse(str(upper), local_vars)
            result = sp.integrate(expr, (var, low_val, up_val))
        else:
            result = sp.integrate(expr, var)
        return sp.simplify(result)

    elif op == "limit":
        eval_pt = safe_parse(str(intent.get("evaluation_point") or "0"), local_vars)
        direction = intent.get("limit_direction") or "+-"
        return sp.limit(expr, var, eval_pt, dir=direction)

    elif op == "solve":
        # Returns the set/list of solutions for expr = 0
        solutions = sp.solve(expr, var)
        return solutions

    elif op == "evaluate":
        if intent.get("evaluation_point") is not None:
            eval_pt = safe_parse(str(intent["evaluation_point"]), local_vars)
            return sp.simplify(expr.subs(var, eval_pt))
        return sp.simplify(expr)

    elif op == "simplify":
        return sp.simplify(expr)

    return None


if __name__ == "__main__":
    # question = "Can you solve integral from 2 to 4 of x^2 - 3x + 5 with respect to x?"
    # question = "Wtah antiderivative of x^2 - 3x + 5?"
    # question = "Find the derivative of x^3 + 2x^2 + x + 1? What is the best receipe for making chicken soup?"
    # question = "Is the limit of (sin(y)/y) as y approaches 0 1?"
    # question = "What is 1+1?"
    # question = "What is the capital of France?"
    # question = "How to remove the French language pack in Linux?"

    # NOTE: The primary variable in JSON is z here.
    question = "Let f(x, y) = (y^3)(z^2). Find the partial derivative of f with respect to z."
    print(f"Question: {question}\n")

    # Extracts JSON intent using Gemma3:4b
    intent = extract_math_intent(question)
    print("Extracted problem intent in JSON:")
    print(json.dumps(intent, indent=4))

    # Solves the problem with SymPy
    sympy_solution = solve_with_sympy(intent)
    print(f"\nSymPy verified solution: {sympy_solution}")
