"""A misroute that is not on the list of known misroutes fails the run."""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

SUITE = """
import pytest
from ovoscope.routing import TALLY

# (row id, utterance, the intent it reaches)
ROWS = {rows!r}


@pytest.mark.parametrize("row", ROWS, ids=[r[0] for r in ROWS])
def test_row(row):
    TALLY.assert_routed(row[1], "skill.me:right", ["skill.me:" + row[2]])
"""
NEGATIVE = """
from ovoscope.routing import TALLY


def test_negative():
    TALLY.assert_not_routed("sing", ["skill.me:right"], ["skill.me:{got}"])
"""
CONFIG = "[pytest]\novoscope_known_misroutes = known.json\novoscope_min_routing_rate = 0\n"


ISSUE = "me/skill#7"


def _row(row_id, utterance, issue=ISSUE):
    return {"test": f"test_suite.py::test_row[{row_id}]", "utterance": utterance,
            "issue": issue}


@pytest.fixture(autouse=True)
def no_github(monkeypatch):
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.setenv("GITHUB_API_URL", "http://127.0.0.1:1")


@pytest.fixture
def run(pytester):
    """Run a suite of rows against a list, in a process of its own."""
    def _run(suite, *args, misroutes=(), unstable=(), engine=None):
        pytester.makeini(CONFIG)
        pytester.path.joinpath("known.json").write_text(json.dumps(
            {"engine": engine or {}, "misroutes": list(misroutes), "unstable": list(unstable)}))
        if not isinstance(suite, str):
            suite = SUITE.format(rows=suite)
        pytester.makepyfile(test_suite=suite)
        return pytester.runpytest_subprocess(*args)
    return _run


class TestTheList:

    def test_a_new_misroute_fails_its_test(self, run):
        result = run([("a", "sun", "right"), ("b", "rain", "wrong")])
        result.assert_outcomes(passed=1, failed=1)
        assert result.ret == 1
        result.stdout.fnmatch_lines(["*'rain'*not a known misroute*",
                                     "*new misroute: test_suite.py::test_row?b? 'rain'"])

    def test_a_known_misroute_skips(self, run):
        result = run([("a", "sun", "right"), ("b", "rain", "wrong")],
                     misroutes=[_row("b", "rain")])
        result.assert_outcomes(passed=1, skipped=1)
        assert result.ret == 0

    def test_a_known_misroute_that_routes_right_fails_the_session(self, run):
        result = run([("a", "sun", "right")], misroutes=[_row("a", "sun")])
        result.assert_outcomes(passed=1)
        assert result.ret == 1
        result.stdout.fnmatch_lines(
            ["*it routes right: test_suite.py::test_row?a? 'sun'"])

    @pytest.mark.parametrize("got", ["right", "wrong"])
    def test_an_unstable_row_never_fails(self, run, got):
        assert run([("a", "sun", got)], unstable=[_row("a", "sun")]).ret == 0

    def test_one_utterance_in_two_locales_is_two_requests(self, run):
        rows = [("pt-PT", "chove", "wrong"), ("pt-BR", "chove", "wrong")]
        result = run(rows, misroutes=[_row("pt-PT", "chove")])
        result.assert_outcomes(skipped=1, failed=1)

    @pytest.mark.parametrize("got, listed, status", [
        ("right", False, 1), ("right", True, 0), ("other", True, 1)])
    def test_a_negative_row_is_listed_in_both_directions(self, run, got, listed, status):
        entry = {"test": "test_suite.py::test_negative", "utterance": "sing", "issue": ISSUE}
        result = run(NEGATIVE.format(got=got), misroutes=[entry] if listed else [])
        assert result.ret == status

    def test_a_row_that_did_not_run_does_not_fail(self, run):
        rows = [("a", "sun", "right"), ("b", "rain", "wrong")]
        assert run(rows, "-k", "a", misroutes=[_row("b", "rain")]).ret == 0

    @pytest.mark.parametrize("args", [(), ("-k", "a"), ("-n", "2")])
    def test_a_listed_row_that_is_gone_fails_the_session(self, run, args):
        result = run([("a", "sun", "right")], *args, misroutes=[_row("b", "rain")])
        assert result.ret == 1
        result.stdout.fnmatch_lines(["*there is no such test: test_suite.py::test_row?b?"])

    def test_a_run_of_one_row_does_not_look_for_the_others(self, run):
        rows = [("a", "sun", "right"), ("b", "rain", "wrong")]
        assert run(rows, "test_suite.py::test_row[a]", misroutes=[_row("b", "rain")]).ret == 0

    def test_a_run_of_the_last_failures_does_not_look_for_the_others(self, run):
        listed = [_row("b", "rain")]
        assert run([("b", "rain", "wrong"), ("c", "snow", "wrong")], misroutes=listed).ret == 1
        # "c" is corrected, and --lf collects "c" only
        result = run([("b", "rain", "wrong"), ("c", "snow", "right")], "--lf", misroutes=listed)
        result.assert_outcomes(passed=1)
        assert result.ret == 0

    def test_a_run_without_the_cache_looks_for_the_others(self, run):
        result = run([("a", "sun", "right")], "-p", "no:cacheprovider",
                     misroutes=[_row("b", "rain")])
        assert result.ret == 1

    def test_xdist_workers_hand_their_outcomes_to_the_controller(self, run):
        result = run([("a", "sun", "right"), ("b", "rain", "right")], "-n", "2",
                     misroutes=[_row("a", "sun")])
        assert result.ret == 1
        result.stdout.fnmatch_lines(["*it routes right: *'sun'"])

    def test_another_engine_version_is_named(self, run):
        result = run([("a", "sun", "wrong")], engine={"ovos-m2v-pipeline": "0.0.1"})
        result.stdout.fnmatch_lines(["*list was written with*0.0.1*"])

    @pytest.mark.parametrize("content", [None, "no json", "[]", "{}"])
    def test_a_list_that_cannot_be_read_stops_the_run(self, pytester, content):
        pytester.makeini(CONFIG)
        if content is not None:
            pytester.path.joinpath("known.json").write_text(content)
        result = pytester.runpytest_subprocess()
        assert result.ret == pytest.ExitCode.USAGE_ERROR
        result.stderr.fnmatch_lines(["*ovoscope_known_misroutes: cannot read*"])

    @pytest.mark.parametrize("issue", [
        None, "", "later", "#7", "me/skill", "me/skill#0", "me/skill#7 and more",
        "https://github.com/me/skill/pull/7", "https://example.com/issues/7"])
    @pytest.mark.parametrize("key", ["misroutes", "unstable"])
    def test_a_row_without_an_issue_stops_the_run(self, run, key, issue):
        result = run([("a", "sun", "wrong"), ("b", "rain", "wrong")],
                     **{key: [_row("a", "sun"), _row("b", "rain", issue)]})
        assert result.ret == pytest.ExitCode.USAGE_ERROR
        result.stderr.fnmatch_lines(
            ["*Open an issue*", "test_suite.py::test_row?b? 'rain': *owner/repo#number*"])
        result.stderr.no_fnmatch_line("*'sun'*")

    def test_a_row_has_an_issue_field(self, run):
        row = _row("a", "sun")
        del row["issue"]
        assert run([("a", "sun", "wrong")], misroutes=[row]).ret == pytest.ExitCode.USAGE_ERROR

    @pytest.mark.parametrize("issue", [ISSUE, "https://github.com/me/skill/issues/7"])
    def test_an_issue_is_a_reference_or_a_url(self, run, issue):
        assert run([("a", "sun", "wrong")], misroutes=[_row("a", "sun", issue)]).ret == 0

    def test_without_a_list_a_misroute_skips(self, pytester):
        pytester.makepyfile(test_suite=SUITE.format(
            rows=[("a", "sun", "right")] * 4 + [("b", "rain", "wrong")]))
        result = pytester.runpytest_subprocess()
        result.assert_outcomes(passed=4, skipped=1)
        assert result.ret == 0

    def test_clean_negative_checks_print_no_summary(self, pytester):
        pytester.makepyfile(test_suite=NEGATIVE.format(got="other"))
        result = pytester.runpytest_subprocess()
        assert result.ret == 0
        result.stdout.no_fnmatch_line("*m2v routing rate*")


@pytest.fixture
def github(monkeypatch):
    """A GitHub API. Issue 6 is a pull request, 7 is closed, 8 is open, 403 is at
    the rate limit, 410 is deleted, and the others do not exist."""
    asked = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append((self.path, self.headers["Authorization"]))
            number = self.path.rsplit("/", 1)[1]
            answer = {"6": {"state": "open", "pull_request": {}}, "7": {"state": "closed"},
                      "8": {"state": "open"}}.get(number, {})
            self.send_response(200 if answer else {"403": 403, "410": 410}.get(number, 404))
            self.end_headers()
            self.wfile.write(json.dumps(answer).encode())

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("GITHUB_API_URL", f"http://127.0.0.1:{server.server_port}")
    yield asked
    server.shutdown()
    server.server_close()


class TestTheCheckOfTheIssues:

    @pytest.fixture
    def check(self, pytester):
        """Check a list with one row for each issue number."""
        def _check(*numbers):
            pytester.path.joinpath("known.json").write_text(json.dumps(
                {"engine": {}, "unstable": [],
                 "misroutes": [_row(n, f"say {n}", f"me/skill#{n}") for n in numbers]}))
            # a test module that breaks on import, because the check must run no test
            pytester.makepyfile(test_suite="raise SystemExit('the suite ran')")
            return pytester.run(sys.executable, "-m", "ovoscope.cli", "known-misroutes",
                                "--check-issues", "known.json")
        return _check

    def test_open_issues_pass(self, check, github):
        result = check(8)
        assert result.ret == 0
        result.stdout.fnmatch_lines(["1 of 1 rows have an open issue"])

    @pytest.mark.parametrize("number, state", [
        (6, "missing"), (7, "closed"), (410, "missing"), (999999, "missing")])
    def test_an_issue_that_is_not_open_fails(self, check, github, number, state):
        result = check(8, number)
        assert result.ret == 1
        named = [line for line in result.stderr.lines if line.startswith("  ")]
        assert named == [f"  {state}: me/skill#{number}: "
                         f"test_suite.py::test_row[{number}] 'say {number}'"]

    def test_without_a_network_it_warns_that_nothing_was_checked(self, check):
        result = check(7, 8)
        assert result.ret == 0
        result.stderr.fnmatch_lines(["WARNING: *2 of 2 rows were not checked."])

    def test_a_rate_limit_warns_and_hides_no_closed_issue(self, check, github):
        assert check(403, 8).ret == 0
        result = check(403, 7)
        assert result.ret == 1
        result.stderr.fnmatch_lines(["WARNING: *1 of 2 rows were not checked.",
                                     "  closed: me/skill#7: *"])

    @pytest.mark.parametrize("token", ["secret", None])
    def test_the_token_is_optional(self, check, github, monkeypatch, token):
        if token:
            monkeypatch.setenv("GITHUB_TOKEN", token)
        check(8)
        assert github == [("/repos/me/skill/issues/8", token and f"Bearer {token}")]

    def test_a_list_that_cannot_be_read(self, check, pytester):
        result = pytester.run(sys.executable, "-m", "ovoscope.cli", "known-misroutes",
                              "--check-issues", "absent.json")
        assert result.ret == 2
        result.stderr.fnmatch_lines(["*cannot read the list absent.json*"])

    def test_the_suite_does_not_ask(self, run, github, monkeypatch):
        monkeypatch.setenv("GITHUB_TOKEN", "secret")
        assert run([("a", "sun", "wrong")], misroutes=[_row("a", "sun")]).ret == 0
        assert github == []


# "snow" is wrong in the first run only
FLAPPING = """
import pathlib
from ovoscope.routing import TALLY

COUNT = pathlib.Path(__file__).with_name("count")


def test_always():
    TALLY.assert_routed("chuva não", "skill.me:right", ["skill.me:wrong"])


def test_sometimes():
    first = not COUNT.exists()
    COUNT.touch()
    TALLY.assert_routed("snow", "skill.me:right", ["skill.me:" + ("wrong" if first else "right")])


def test_never():
    TALLY.assert_routed("sun", "skill.me:right", ["skill.me:right"])
"""


class TestTheCommand:

    def _command(self, pytester, *args):
        return pytester.run(sys.executable, "-m", "ovoscope.cli", "known-misroutes", *args)

    def test_it_lists_the_wrong_and_the_unstable_requests(self, pytester):
        pytester.makepyfile(test_suite=FLAPPING)
        result = self._command(pytester, "--runs", "2", "-o", "known.json",
                               "--issue", ISSUE, "test_suite.py")
        assert result.ret == 0
        result.stdout.fnmatch_lines([
            "3 requests in 2 runs: 1 always wrong, 1 unstable",
            "  added misroute: test_suite.py::test_always 'chuva não'",
            "  added unstable: test_suite.py::test_sometimes 'snow'"])
        data = json.loads(pytester.path.joinpath("known.json").read_text(encoding="utf-8"))
        assert data["misroutes"] == [
            {"test": "test_suite.py::test_always", "utterance": "chuva não", "issue": ISSUE}]
        assert data["unstable"] == [
            {"test": "test_suite.py::test_sometimes", "utterance": "snow", "issue": ISSUE}]

    def test_it_prints_the_new_rows_without_an_issue_and_does_not_write_them(
            self, pytester):
        pytester.makepyfile(test_suite=FLAPPING)
        result = self._command(pytester, "--runs", "2", "-o", "known.json", "test_suite.py")
        assert result.ret == 1
        result.stderr.fnmatch_lines(["*2 new rows have no issue*"])
        printed = [json.loads(line.split(": ", 1)[1]) for line in result.stderr.lines
                   if line.startswith(("  misroute: ", "  unstable: "))]
        assert printed == [
            {"test": "test_suite.py::test_always", "utterance": "chuva não", "issue": ""},
            {"test": "test_suite.py::test_sometimes", "utterance": "snow", "issue": ""}]
        data = json.loads(pytester.path.joinpath("known.json").read_text(encoding="utf-8"))
        assert (data["misroutes"], data["unstable"]) == ([], [])

    def test_an_issue_that_is_no_issue_is_refused(self, pytester):
        result = self._command(pytester, "--issue", "later")
        assert result.ret == 2
        result.stderr.fnmatch_lines(["*'later' is not an issue*"])

    @pytest.mark.parametrize("number, state", [(7, "closed"), (9, "missing")])
    def test_an_issue_that_is_not_open_is_refused_before_the_runs(
            self, pytester, github, number, state):
        result = self._command(pytester, "--issue", f"me/skill#{number}")
        assert result.ret == 1
        result.stderr.fnmatch_lines([f"*me/skill#{number} is {state}*"])
        result.stdout.no_fnmatch_line("run 1 *")

    def test_an_old_row_with_a_closed_issue_fails(self, run, pytester, github):
        run([("a", "sun", "wrong")], misroutes=[_row("a", "sun")])
        result = self._command(pytester, "--runs", "1", "-o", "known.json", "test_suite.py")
        assert result.ret == 1
        result.stderr.fnmatch_lines(["  closed: me/skill#7: test_suite.py::test_row?a? 'sun'"])

    def test_it_replaces_the_list_that_the_suite_uses(self, run, pytester):
        run([("a", "sun", "right"), ("b", "rain", "wrong"), ("c", "snow", "wrong")],
            misroutes=[_row("a", "sun"), _row("c", "snow", "me/skill#8")])
        result = self._command(pytester, "--runs", "1", "-o", "known.json", "test_suite.py",
                               "--issue", ISSUE,
                               "--pytest-args=-k 'a or b or c'")
        assert result.ret == 0
        changes = [line for line in result.stdout.lines if line.startswith("  ")]
        assert changes == ["  added misroute: test_suite.py::test_row[b] 'rain'",
                           "  removed misroute: test_suite.py::test_row[a] 'sun'"]
        data = json.loads(pytester.path.joinpath("known.json").read_text(encoding="utf-8"))
        assert data["misroutes"] == [_row("b", "rain"), _row("c", "snow", "me/skill#8")]

    def test_an_old_list_that_cannot_be_read_stops_the_command(self, pytester):
        pytester.path.joinpath("known.json").write_text("no json")
        result = self._command(pytester, "--runs", "1", "-o", "known.json")
        assert result.ret == 1
        result.stderr.fnmatch_lines(["*cannot read the old list known.json*"])
        assert pytester.path.joinpath("known.json").read_text() == "no json"

    @pytest.mark.parametrize("suite, reason", [
        ("def test_bad():\n    assert False\n", "*pytest ended with exit code 1*"),
        ("def test_ok():\n    pass\n", "*made no routing check*"),
    ])
    def test_a_run_that_says_nothing_about_routes_writes_no_list(self, pytester, suite, reason):
        pytester.makepyfile(test_suite=suite)
        result = self._command(pytester, "--runs", "1", "-o", "known.json", "test_suite.py")
        assert result.ret == 1
        result.stderr.fnmatch_lines([reason])
        assert not pytester.path.joinpath("known.json").exists()
