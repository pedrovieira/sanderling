"""Pin the actual published Preview 28 Linux archive and source builds derived from it."""
from hashlib import sha256

from review_combined_calls import check, parse


PUBLISHED28 = {
    "tag": "v0.1.0-preview.28",
    "revision": "0938709b15af6ded620d8adba2b96e307d28bf78",
    "asset": "sanderling-0.1.0-preview.28-linux-x64.tar.xz",
    "asset_id": 981502112,
    "archive_sha256": "8bcd70f89a4ac963960200cd66ff1edcb6b63e7798f06bc1ef825914ccd19a67",
    "sha256": "920a8ac6790b9c375264f71034b5a39055fabf53998620b1186f89468f1c308e",
    "checksums_sha256": "6bf8e84d99c4b04efa328748db82141fac95dd73ed6a1f674ac505ab6609c70a",
}
REVISIONS28 = {
    "u": "5b79f394de95e0f14dcaadc5301069875c3325fe",
    "k": "ffc102c2539cce2942f99e08f7137b638dc051df",
    "f": "9d3661168f4a624491c423ccf55fcbd08013d512",
    "t": "cd5cc6d2d1d445ca005be79e89c9f8664367079a",
    "q": "8e1277d578c6b3582c175caa596ddd91563a54b8",
    "d": "85205186148c6dcc08013cf84a1cbad7ed61168f",
    "o": "77222558c03f1af5c152067eb68b6b647d8337bc",
    "v": "f4cd6dc0838d5d260c91eb99b5bff4ff0251e701",
    "j": "11d43081d751d42bbc24c61e263bfd91e15622d2",
    "h": "67ad0e175d1535b8c07a44f2273804f6aa9e5176",
    "s": "538f486eba40072c448d92a9a5da356a14761841",
    "b": "86b949de0396088590d641bb81d92c7eda871fb7",
    "l": "a99f88e5d572e19d675f0825755299c294b4f5fb",
    "g": "3a82ce950a94cdf9b9bb8db55353c8165662d85f",
    "8": PUBLISHED28["revision"],
    "m": "326427fc31b9c7b11aec1948816a2ddaede4fefe",
    "e": "20414e41bef50aa37f29c55dc0534ff372273e28",
}
PREVIEW28_INPUTS = {
    "lock": "55a0aa7e318067394f41f738e4e914f324034e66068656bd397c62eb8076e2e7",
    "profile": "6f9329f7f2642feee2ecc37947545700a0c054ab062c945addd07052ce57dc59",
    "resources": {
        "lists/easylist.txt": "5e7ce5b85bbead7c716f55c8ee1f56df58ad1c09c936efbd9ebc399dfa216552",
        "lists/easyprivacy.txt": "32dcf24e22c96b641ce7a18702334dd826151389bdc9f473cadc6e123985db58",
        "lists/README.txt": "49212ab986a2b4add8e0d14086d079a2dced69ca5b49f25efd24fc312fb9c6bb",
        "extensions/README.txt": "0a41613dbe48be6743218abd7189464657b809bcdf85568eaa8bc79a8393cfc2",
    },
}


EXECUTOR_PROFILE_REVISION = "538f486eba40072c448d92a9a5da356a14761841"
EXECUTOR_PROFILE_FILES = [
    ["644a990cc52bd5f6d8db0d751b385e59da94dcaa3d22ed89360767606eed1c01", "packaging/profile/linux.profdata.xz"],
    ["fdc67cbd0cdd368aca8805cb26ca8baa8d3a38dd7cac3c12f5081599431272e4", "target/profile/often.profdata"],
]


def verify_metadata(metadata):
    release = PUBLISHED28
    check(metadata["id"] == 506069809 and metadata["tag_name"] == release["tag"] and
          metadata["target_commitish"] == release["revision"] and not metadata["draft"] and
          metadata["published_at"] == "2027-01-01T03:00:57Z", "Wrong GitHub release")
    for name, asset_id, size, digest in (
            (release["asset"], release["asset_id"], 49629912, release["archive_sha256"]),
            ("SHA256SUMS.txt", 981502103, 1219, release["checksums_sha256"])):
        assets = [a for a in metadata["assets"] if a["name"] == name]
        check(len(assets) == 1 and assets[0]["id"] == asset_id and assets[0]["size"] == size and
              assets[0]["digest"] == "sha256:"+digest and assets[0]["state"] == "uploaded", "Release asset identity")


def verify_receipts(checked, builds):
    release = PUBLISHED28
    verify_metadata(parse(checked["8-github-release.json"]))
    manifest = checked["8-SHA256SUMS.txt"]
    check(sha256(manifest).hexdigest() == release["checksums_sha256"] and
          [release["archive_sha256"], release["asset"]] in [r.split() for r in manifest.decode().splitlines()],
          "Published Preview 28 checksums")
    check(builds["spec"]["builds"]["8"] == release and builds["hashes"]["8"] == release["sha256"] and
          parse(checked["8-release.json"]) == dict(source=release,resources=PREVIEW28_INPUTS["resources"]),
          "Published Preview 28 binary and runtime data")
    for label in set(builds["hashes"]) & (REVISIONS28.keys() - {"8"}):
        source = builds["spec"]["builds"][label]
        if source["revision"] == EXECUTOR_PROFILE_REVISION:
            selected = checked[label+"-selected-profile.sha256"].decode().splitlines()
            check([line.split() for line in selected] == EXECUTOR_PROFILE_FILES, "Actual unified Linux profile")
        lines = [r.split() for r in checked[label+"-inputs.sha256"].decode().splitlines()]
        check(source["revision"] == REVISIONS28[label] == checked[label+"-revision.txt"].decode().strip() and
              [PREVIEW28_INPUTS["lock"], "Cargo.lock"] in lines and
              [PREVIEW28_INPUTS["profile"], "packaging/profile/often.profdata.xz"] in lines and
              checked[label+"-builds.sha256"].decode().split() == [builds["hashes"][label],"sanderling"],
              "Preview 28 build provenance "+label)
