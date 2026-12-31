"""Pinned inputs for the isolated key-order study. Use with review_combined_calls."""
import re

import review_combined_calls as base

REPO = "sanderlingbrowser/sanderling"
WORKFLOW = ".github/workflows/speedometer-linux-build.yml"
TEST = "Run the J8 compiler, framework and executor tests"
RELEASE = "sanderling-0.1.0-preview.25-linux-x64.tar.xz"
RELEASE_SHA = "caf26c3413da9a7a10f5637a0e47ad2d321b7e9c5ee84053a7aefe9c574f4f7e"
LOCK = "3f4032871a251642411c4dbbe04a54a7be7439e48a71830e233b6b695656b13e"
HEAD_LOCK = "b388ad9349c8a331dcd0bb0f49f5d75e28705a840c5d50466717f06a89c63755"
PROFILE = "5d1f39039891eed60e5808f94e8c748a3fa11eb7ae25f6c620c2d86178a6da63"
RUST = "09a4ad6b65feb4e363c5625faf96a1e53db026b5"
# Build workflow run, artifact and workflow commit. The source commit is separate.
BUILDS = {
    "I": (52901647382, "linux-inline25", "3d6f6975aa145cb227566eb37373aeb15c446586"),
    "C": (52939123228, "linux-combinedcalls25", "d911eb365083fb3483f3d6722ff3a576615fe9ca"),
    "H": (52940205901, "linux-publicpr9", "3b465c0e630acd74512277128e127fba8b856b7e"),
    "Q": (52950072616, "linux-keyorder25", "3dd5b9ad376253ff7388a1f49179a49eeb7b9b41"),
    "B": (52951677100, "linux-prkeyorder25", "d426e480b68aad77b23741eef7a2eb49c45a1644"),
}
EXTRA = {
    "B": ("PR 9 merged with main and the key-order fix", "925ac2103327811f8f17d56c62ecfa4452b9a328", "088090b2dcbe25799c782b9a7e0b2a7ba0e717dd9f7cb86b0135f24b34b3236c"),
    "Q": ("Ordinary numeric-looking names", "c5959a8627162732a10d40adb28c2d262196180b", "ec9928ced47f14ba062fb731c9ad7e96d687079a8803f594258b793a3f9ce075"),
}
CASES = {
    "j8-keys-length.js": ("keys length ok", "63972e784d0b7b09cdc3322810fac64b450ad2411ffa81677b4cd5784249140e"),
    "j8-numeric-names.js": ("numeric names ok", "0a6f0aa686b55909bcf4d8a1aa201575eeee03615ab196aa7cd9a7adcc13421e"),
}
SAME = "RICQB"
# Study appends H and reverses each row on the same scoring host.
STUDY = base.Study(SAME, (0, 1, 5, 2, 4, 3), SAME)
PAGES = {"pricing": (60, ("load_ms", "calls", "repeated")), "reports": (40, ("load_ms", "metrics"))}
# bench_engine shuffles a list in insertion order with seed 11 and reverses
# each following round. Rotate that input by two places per independent VM.
PAGE_JOBS = {
    (page if i == 0 else f"{page}-{i+1}"): (page, i+1, STUDY.keys[shift:] + STUDY.keys[:shift])
    for page in PAGES for i, shift in enumerate((0, 2, 4))
}
BLOCKS = [str(h) for h in range(STUDY.hosts)] + list(PAGE_JOBS)


def configure():
    base.check(set(BUILDS) == set(STUDY.keys) - {"R"}, "Build pins and study labels differ")
    # Only extend the two lookup tables used by Study.validate and manifest in this process.
    for k in STUDY.keys:
        if k in EXTRA:
            _, revision, digest = EXTRA[k]
            base.check(base.REVISIONS.setdefault(k, revision) == revision
                       and base.PINNED.setdefault(k, digest) == digest, f"Conflicting pins for {k}")
        if k != "R":
            run, artifact, ci = BUILDS[k]
            base.check(run > 0 and artifact.startswith("linux-") and re.fullmatch("[a-f0-9]{40}", ci)
                       and re.fullmatch("[a-f0-9]{40}", base.REVISIONS[k]), f"Pin {k} CI and revision")
    STUDY.validate()
