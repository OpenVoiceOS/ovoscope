"""End2end suites on the m2v prototype pipeline, gated by a routing rate.

The m2v prototype pipeline builds its intent prototypes at boot from the
skills' own ``.intent`` files, embedded with the published model, and it
routes some requests to a wrong intent. A suite on this pipeline records
every routing check in :data:`TALLY`:

- a request that reaches the expected intent keeps its test, and the test
  goes on to assert what the skill does;
- a request that m2v routes elsewhere skips its test, and the skip names
  the intents it got;
- with a list of known misroutes (the ``ovoscope_known_misroutes`` ini
  value), only a request on the list skips. Any other misroute fails its
  test, and a listed request that routes right fails the session;
- at the end of the session the ovoscope pytest plugin fails the run when
  the routing rate is below the ``ovoscope_min_routing_rate`` ini value
  (default 0.8).

The rate is the expected routes reached, divided by those plus every
misroute. A negative check that nothing claimed is not counted, so a boot
that routes nothing cannot pass on negative checks alone.

Usage::

    from ovoscope.routing import TALLY, get_prototype_minicroft

    minicroft = get_prototype_minicroft(["my-skill.author"], lang="en-US")
    ...
    TALLY.assert_routed(utterance, "my-skill.author:my_intent", fired_types)
"""
import dataclasses
import json
import os
import re
from importlib import metadata
from pathlib import Path
from typing import Dict, FrozenSet, Iterable, List, Optional, Set, Tuple, Union
from unittest import SkipTest
from urllib.error import HTTPError
from urllib.request import Request as HttpRequest, urlopen

from ovos_spec_tools import canonical_intent_topic

from ovoscope import (M2V_PROTOTYPE_PIPELINE, M2V_PUBLISHED_MODEL, MiniCroft,
                      get_m2v_minicroft)
from ovoscope.golden_minicroft import warm_m2v_models

__all__ = ["PIPELINE", "DEFAULT_MIN_ROUTING_RATE", "RoutingTally", "TALLY",
           "KnownMisroutes", "get_prototype_minicroft"]

PIPELINE: List[str] = list(M2V_PROTOTYPE_PIPELINE)
DEFAULT_MIN_ROUTING_RATE = 0.8
UNMATCHED = "ovos.intent.unmatched"

Topics = Union[str, Iterable[str]]
#: a checked request: the pytest node id and the utterance. The utterance is
#: not enough, because two locales can share it.
Request = Tuple[str, str]
#: the packages that decide a route, recorded in the list of known misroutes
ENGINE_PACKAGES = ("ovos-m2v-pipeline", "model2vec")
_ISSUE = re.compile(r"(?:https://github\.com/)?([\w.-]+/[\w.-]+)(?:#|/issues/)([1-9]\d*)", re.ASCII)


def get_prototype_minicroft(skill_ids: Union[List[str], str],
                            lang: Optional[str] = None,
                            **kwargs) -> MiniCroft:
    """A READY MiniCroft on the m2v prototype pipeline, its models loaded.

    The boot uses the published model with no classifier stage, so every
    label the loaded skills register from their ``.intent`` files is served
    by prototype mode. ``kwargs`` go to :func:`ovoscope.get_m2v_minicroft`
    and from there to :func:`ovoscope.get_minicroft` (``extra_pipelines``,
    ``max_wait``, ``secondary_langs``, ...).
    """
    minicroft = get_m2v_minicroft(skill_ids, model=M2V_PUBLISHED_MODEL,
                                  lang=lang, classifier=False, **kwargs)
    warm_m2v_models(minicroft)
    return minicroft


def _topics(topics: Topics) -> Set[str]:
    """Canonical topics; a single string is one topic."""
    if isinstance(topics, str):
        topics = [topics]
    return {canonical_intent_topic(t) for t in topics}


def _routed_to(fired: Set[str]) -> List[str]:
    """The fired topics that name where the request went."""
    return sorted(t for t in fired if t == UNMATCHED
                  or (":" in t and not t.startswith("recognizer_loop:")))


def engine_versions() -> Dict[str, str]:
    """The installed version of each package in :data:`ENGINE_PACKAGES`."""
    versions = {}
    for package in ENGINE_PACKAGES:
        try:
            versions[package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            versions[package] = "absent"
    return versions


def issue_reference(value: object) -> str:
    """``value`` as ``owner/repo#number``. It can also be the URL of the issue."""
    match = _ISSUE.fullmatch(value) if isinstance(value, str) else None
    if match is None:
        raise ValueError(f"{value!r} is not an issue: write owner/repo#number "
                         f"or the URL of a GitHub issue")
    return f"{match[1]}#{match[2]}"


def issue_states(issues: Iterable[str]) -> Dict[str, str]:
    """The state of each issue on GitHub.

    It is ``"open"``, ``"closed"``, ``"missing"`` or ``"unknown"``. A deleted
    issue, a pull request and an issue that the token cannot see are missing.
    It is unknown when GitHub gives no answer, as at the rate limit. The token
    in ``GH_TOKEN`` or ``GITHUB_TOKEN`` is optional.
    """
    api = os.environ.get("GITHUB_API_URL", "https://api.github.com")
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    states = dict.fromkeys(sorted(set(issues)), "unknown")
    for issue in states:
        request = HttpRequest(f"{api}/repos/{issue.replace('#', '/issues/')}",
                              headers=headers)
        try:
            with urlopen(request, timeout=5) as response:
                answer = json.load(response)
            states[issue] = "missing" if "pull_request" in answer else answer["state"]
        except HTTPError as exc:
            if exc.code in (404, 410):
                states[issue] = "missing"
        except (OSError, ValueError):
            break  # no network: the other issues would fail the same way
    return states


@dataclasses.dataclass(frozen=True)
class KnownMisroutes:
    """The requests of a suite that m2v is known to route wrong.

    ``misroutes`` went wrong in every run that wrote the list. ``unstable``
    went wrong in some of them, so neither result of these fails a run.
    ``issues`` has the issue that plans the repair of each request.
    """
    misroutes: FrozenSet[Request]
    unstable: FrozenSet[Request] = frozenset()
    engine: Dict[str, str] = dataclasses.field(default_factory=dict)
    issues: Dict[Request, str] = dataclasses.field(default_factory=dict)

    @classmethod
    def from_runs(cls, runs: List[Dict[Request, bool]]) -> "KnownMisroutes":
        """The list for the outcomes of several runs of one suite."""
        wrong = [{r for r, right in run.items() if not right} for run in runs]
        right = [{r for r, right in run.items() if right} for run in runs]
        ever_wrong, ever_right = set().union(*wrong), set().union(*right)
        return cls(frozenset(ever_wrong - ever_right),
                   frozenset(ever_wrong & ever_right), engine_versions())

    @classmethod
    def load(cls, path: Union[str, Path]) -> "KnownMisroutes":
        """Read a list. A row without an issue is a ``ValueError``."""
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        issues, bad = {}, []
        for entry in data["misroutes"] + data["unstable"]:
            request = entry["test"], entry["utterance"]
            try:
                issues[request] = issue_reference(entry.get("issue"))
            except ValueError as exc:
                bad.append(f"{request[0]} {request[1]!r}: {exc}")
        if bad:
            raise ValueError(
                "each row needs the issue that plans its repair. Open an issue, or "
                "use the open one with the same cause, and put it in the \"issue\" "
                "field of the row:\n" + "\n".join(bad))
        misroutes, unstable = (
            frozenset((entry["test"], entry["utterance"]) for entry in data[key])
            for key in ("misroutes", "unstable"))
        return cls(misroutes, unstable, data["engine"], issues)

    def with_issues(self, issues: Dict[Request, str]) -> "KnownMisroutes":
        """The rows of this list that have an issue in ``issues``."""
        return dataclasses.replace(
            self, misroutes=self.misroutes & issues.keys(),
            unstable=self.unstable & issues.keys(),
            issues={r: issues[r] for r in self.misroutes | self.unstable if r in issues})

    def rows_by_issue_state(self) -> Dict[str, List[str]]:
        """The rows under the state of their issue, see :func:`issue_states`."""
        states = issue_states(self.issues.values())
        rows: Dict[str, List[str]] = {}
        for (test, utterance), issue in sorted(self.issues.items()):
            rows.setdefault(states[issue], []).append(f"{issue}: {test} {utterance!r}")
        return rows

    def rows(self) -> Set[Tuple[str, str, str]]:
        """Every listed request as (kind, test, utterance)."""
        return ({("misroute", *request) for request in self.misroutes}
                | {("unstable", *request) for request in self.unstable})

    def write(self, path: Union[str, Path]) -> None:
        def entries(requests):
            return [{"test": test, "utterance": utterance,
                     "issue": self.issues[test, utterance]}
                    for test, utterance in sorted(requests)]
        data = {"engine": self.engine, "misroutes": entries(self.misroutes),
                "unstable": entries(self.unstable)}
        Path(path).write_text(
            json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _request(utterance: str) -> Request:
    # pytest sets "<node id> (call)"; the variable is absent outside pytest
    test = os.environ.get("PYTEST_CURRENT_TEST", "").rsplit(" (", 1)[0]
    return test, utterance


class RoutingTally:
    """The routing checks an end2end session made, and which went right."""

    def __init__(self):
        self.hits: List[str] = []
        self.misses: List[str] = []
        #: whether every check of a request went right, clean negatives included
        self.outcomes: Dict[Request, bool] = {}
        #: the known misroutes of the suite, None when it has no list
        self.known: Optional[KnownMisroutes] = None
        #: listed tests that the collected test files do not have
        self.stale: List[str] = []

    @property
    def total(self) -> int:
        return len(self.hits) + len(self.misses)

    @property
    def rate(self) -> Optional[float]:
        """Expected routes reached over those plus misroutes, or None when
        nothing was recorded."""
        return len(self.hits) / self.total if self.total else None

    def add_outcome(self, request: Request, right: bool) -> None:
        """Note one check of ``request``; one wrong check makes it wrong."""
        self.outcomes[request] = self.outcomes.get(request, True) and right

    def miss(self, utterance: str, detail: str) -> None:
        """Count a misroute, then skip the calling test, or fail it when the
        suite has a list of known misroutes and this request is not on it."""
        self.misses.append(f"{utterance!r}: {detail}")
        request = _request(utterance)
        self.add_outcome(request, False)
        reason = f"m2v routed {utterance!r} wrong: {detail}"
        if self.known and request not in self.known.misroutes | self.known.unstable:
            raise AssertionError(f"{reason} (not a known misroute)")
        raise SkipTest(reason)

    def record(self, utterance: str, routed: bool, detail: str) -> None:
        """Count one expected route; skip the calling test when it missed."""
        if not routed:
            self.miss(utterance, detail)
        self.hits.append(utterance)
        self.add_outcome(_request(utterance), True)

    def assert_routed(self, utterance: str, expected: Topics,
                      types: Topics) -> None:
        """``utterance`` fired one of the ``expected`` intent topics.

        ``types`` are the message types the request put on the bus. A topic
        with or without the ``.intent`` suffix of older ovos-workshop
        releases matches both forms.
        """
        wanted, fired = _topics(expected), _topics(types)
        self.record(utterance, bool(wanted & fired),
                    f"expected {sorted(wanted)}, got {_routed_to(fired)}")

    def assert_not_routed(self, utterance: str, forbidden: Topics,
                          types: Topics) -> None:
        """``utterance`` fired none of the ``forbidden`` intent topics.

        A clean result is not counted in the rate; a claimed one is a miss.
        """
        claimed = _topics(forbidden) & _topics(types)
        if claimed:
            self.miss(utterance, f"{sorted(claimed)} claimed it")
        self.add_outcome(_request(utterance), True)

    def failure(self, min_rate: float) -> Optional[str]:
        """Why the session fails the routing gate, or None when it passes."""
        if self.rate is None or self.rate >= min_rate:
            return None
        return (f"{self.rate:.1%} of {self.total} routing checks went right "
                f"on m2v, below {min_rate:.0%}")

    def known_failures(self) -> List[str]:
        """How the session differs from its list of known misroutes."""
        if self.known is None:
            return []
        listed = self.known.misroutes | self.known.unstable
        wrong = {r for r, right in self.outcomes.items() if not right}
        right = set(self.outcomes) - wrong
        failures = [f"new misroute: {test} {utterance!r}"
                    for test, utterance in sorted(wrong - listed)]
        failures += [f"listed as a misroute, but it routes right: {test} {utterance!r}"
                     for test, utterance in sorted(right & self.known.misroutes)]
        failures += [f"listed, but there is no such test: {test}" for test in self.stale]
        return failures

    def clear(self) -> None:
        self.hits.clear()
        self.misses.clear()
        self.outcomes.clear()
        self.stale.clear()


TALLY = RoutingTally()
