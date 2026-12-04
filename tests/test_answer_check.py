"""answer_check.py: labels, including a regression set of real model answers."""

import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

pytest.importorskip("math_verify")

import answer_check
from answer_check import add_backslashes, boxed_answer, check_answer

DERIVATIVE = {"operation": "derivative", "expression": "x**2", "variable": "x"}
# The 27 calculus v1 problems as gemma3:4b answered them: intent, boxed answer and label
REAL = json.loads((Path(__file__).parent / "fixtures" / "calculus_labels.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", REAL, ids=[c["id"] for c in REAL])
def test_labels_of_real_answers_do_not_change(case):
    assert check_answer(case["intent"], "\\boxed{" + case["boxed"] + "}").label == case["label"]


@pytest.mark.parametrize("case", [c for c in REAL if c["label"] == "verified"],
                         ids=[c["id"] for c in REAL if c["label"] == "verified"])
def test_a_wrong_answer_is_never_verified(case):
    assert check_answer(case["intent"], "\\boxed{" + case["boxed"] + " + 1}").label != "verified" \
        or case["intent"]["operation"] == "integral" and case["intent"]["lower_bound"] is None


def test_a_lucky_match_with_one_case_of_a_piecewise_is_not_verified():
    # "where does f' not exist?" was checked as "what is f'?"
    check = check_answer({"operation": "derivative", "expression": "abs(x - 2)", "variable": "x"}, r"\boxed{2}")
    assert check.label == "unchecked"


@pytest.mark.parametrize("text, boxed", [
    (r"\boxed{2x}", "2x"),
    (r"\boxed{1} then \boxed{\frac{1}{2}}", r"\frac{1}{2}"),
    (r"\boxed{\sqrt{\frac{a}{b}}}", r"\sqrt{\frac{a}{b}}"),
    (r"\boxed{2x", None),
    (r"\boxed{}", None),
    ("no box", None),
])
def test_boxed_answer(text, boxed):
    assert boxed_answer(text) == boxed


@pytest.mark.parametrize("text, fixed", [
    ("2x sin(x) + x^2cos(x)", r"2x \sin(x) + x^2\cos(x)"),
    (r"\frac{ln(x)}{arctan(2x)}", r"\frac{\ln(x)}{\arctan(2x)}"),
    ("sin^2(x) + sinh(x)", r"\sin^2(x) + \sinh(x)"),
    (r"\sin(x) \ln x \arcsin(x)", r"\sin(x) \ln x \arcsin(x)"),
    (r"\operatorname{sin}(x) \text{sin}", r"\operatorname{sin}(x) \text{sin}"),
    (r"\text{using}", r"\text{using}"),
    ("single", "single"),
    ("5", "5"),
])
def test_add_backslashes(text, fixed):
    assert add_backslashes(text) == fixed


@pytest.mark.parametrize("boxed, label", [
    ("2x sin(x) + x^2 cos(x)", "verified"),
    (r"2x \sin(x) + x^2 \cos(x)", "verified"),
    ("2x sin(x) - x^2 cos(x)", "disagree"),
    ("2x cos(x) + x^2 sin(x)", "disagree"),
])
def test_function_names_without_a_backslash_are_understood(boxed, label):
    intent = {"operation": "derivative", "expression": "x**2*sin(x)", "variable": "x"}
    assert check_answer(intent, r"\boxed{" + boxed + "}").label == label


@pytest.mark.parametrize("intent", [
    None, [], "text", {}, {"operation": "derivative"}, {"operation": "derivative", "expression": 5},
    {"operation": "derivative", "expression": "  "}, {"operation": "limit", "expression": "x"},
    {"operation": "integral", "expression": "x", "lower_bound": "0"},
    {"operation": "derivative", "expression": "x**", "variable": "x"},
    {"operation": "derivative", "expression": "x", "variable": "2 bad name"},
    {"operation": "derivative", "expression": "x**2", "variable": 7},
    {"operation": "derivative", "expression": "x**2", "variable": "x", "order": "many"},
    {"operation": "limit", "expression": "x", "evaluation_point": "0", "limit_direction": "sideways"},
    {"operation": "evaluate", "expression": "__import__('os').system('exit 1')"},
])
def test_bad_intents_are_unchecked_or_disagree_but_never_crash(intent):
    assert check_answer(intent, r"\boxed{12345}").label in ("unchecked", "disagree")


def test_a_stuck_sympy_call_is_stopped_and_the_next_check_works():
    stuck = {"operation": "evaluate", "expression": "factorial(10**8) + factorial(10**8 + 1)", "variable": "x"}
    check_answer(DERIVATIVE, r"\boxed{2x}")  # start the process first, so only SymPy is timed
    start = time.perf_counter()
    check = check_answer(stuck, r"\boxed{1}", timeout_s=2)
    assert check.label == "unchecked" and time.perf_counter() - start < 10
    assert check_answer(DERIVATIVE, r"\boxed{2x}").label == "verified"


def test_a_huge_calculation_hits_the_memory_limit_and_the_next_check_works():
    check = check_answer({"operation": "evaluate", "expression": "2**(2**35)", "variable": "x"}, r"\boxed{1}")  # 4 GB
    assert check.label == "unchecked" and ("MemoryError" in check.reason or "died" in check.reason), check
    assert check_answer(DERIVATIVE, r"\boxed{2x}").label == "verified"


def test_the_memory_limit_is_really_applied():
    script = "import answer_check; answer_check._limit_memory(300); x = bytearray(600 * 1024 * 1024)"
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, "-c", script], cwd=root, capture_output=True, text=True)
    assert result.returncode != 0 and "MemoryError" in result.stderr


def test_a_killed_process_is_replaced():
    assert check_answer(DERIVATIVE, r"\boxed{2x}").label == "verified"
    for process in list(answer_check._pool._processes.values()):
        process.kill()
        process.join()
    assert check_answer(DERIVATIVE, r"\boxed{2x}").label in ("unchecked", "verified")
    assert check_answer(DERIVATIVE, r"\boxed{2x}").label == "verified"


def test_simultaneous_checks_do_not_mix_up():
    answers = ["2x", "x", "2x", "3x", "2x", "4x"]
    with ThreadPoolExecutor(6) as pool:
        labels = list(pool.map(lambda a: check_answer(DERIVATIVE, r"\boxed{" + a + "}").label, answers))
    assert labels == ["verified" if a == "2x" else "disagree" for a in answers]


def test_the_sympy_process_stops_when_the_app_is_killed(tmp_path):
    root = Path(__file__).resolve().parents[1]
    script = tmp_path / "app.py"
    script.write_text(rf"""
import sys, time
sys.path.insert(0, {str(root)!r})
import answer_check
if __name__ == "__main__":
    answer_check.check_answer({{"operation": "derivative", "expression": "x**2"}}, r"\boxed{{2x}}")
    print(list(answer_check._pool._processes)[0], flush=True)
    time.sleep(60)
""", encoding="utf-8")
    app = subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE, text=True)
    child = int(app.stdout.readline())
    assert _running(child)
    # on Windows a venv's python.exe starts the real one, so kill the child's actual parent too
    if sys.platform == "win32":
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        f"Stop-Process -Force -Id (Get-CimInstance Win32_Process -Filter 'ProcessId={child}').ParentProcessId"],
                       check=True)
    app.kill()
    deadline = time.time() + 10
    while _running(child) and time.time() < deadline:
        time.sleep(0.2)
    assert not _running(child)


def _running(pid: int) -> bool:
    if sys.platform == "win32":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
        return str(pid) in out
    import os

    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
