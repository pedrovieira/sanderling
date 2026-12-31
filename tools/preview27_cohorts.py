"""Pinned source and compatibility groups shared by capture and offline replay."""
REVISIONS = {
    "Q": "ccbc3310fec76f4492c25bbbd65f2717c1bc7b1f",
    "E": "9b0a91640b2799a2930e94f52d353e6ca477ba76",
    "A": "dd8edb8c20e4f30c2d035167d7db294645b5600c",
    "Z": "106361c387ee038aa06339f42010da6879d7ff9a",
    "W": "5ad306456edb9e5407ea2d3be5456102018d737c",
    "V": "bc814c5513e34ce88f1eb15756bf1b88374352f0",
    "Y": "0ec50c8dbf697ed7217f7ac93bbfc2d237360130",
    "M": "8453966391d52a7aafa4d0ebf46041f6ee1e96cd",
    "J": "93504c0422a164781e94bbc0ab24260437c03978",
    "B": "408d052aad60d2ec8a91c783dad8cebb9dd78bc9",
    "F": "7cd6f7f30d186ba2ce2f9b0d5b4fff36229a8a7f",
    "K": "25df171fc9c3be3d6584560b3f9431cf8f40365b",
    "H": "c25b272b27225e622302891c704461ec8df175fd",
}

PREVIEW27_LABELS = frozenset("YMJBFKH")


def release_name(label):
    if label in ("Z", "A", "E", "Q"):
        return "final Preview 27"
    return "initial Preview 27" if label in PREVIEW27_LABELS else "Preview 25"


def stocks(labels):
    names={"25":"R"}
    if "Y" in labels:
        names["27" if "Z" not in labels else "27-initial"]="Y"
    if "Z" in labels:
        names["27-final"]="Z"
    return names


def stock_pairs(labels):
    refs=list(stocks(labels).values())
    return [(trial,base) for i,trial in enumerate(refs) for base in refs[:i]]


def exact_references(labels):
    if labels == "RWYMZ":
        return {"W":"R", "M":"Y"}
    if labels == "RWZAQ":
        return {"W":"R", "A":"Z", "Q":"Z"}
    if labels == "RWZAE":
        return {"W":"R", "A":"Z", "E":"Z"}
    if labels == "RWZA":
        return {"W":"R", "A":"Z"}
    if labels == "RWVY":
        return {"W": "R", "V": "R"}
    if labels in ("RWYM", "RWYMJ", "RWYMB", "RWYMF", "RWYMK", "RWYMH"):
        return {key: ("R" if key == "W" else "Y") for key in labels if key not in "RY"}
    raise ValueError(f"Unrecognized browser study order {labels}")


def cases_digest(labels):
    if "H" in labels:
        return "ef5686654107f487b53cb5cae95efcb68e72997a2673423e3bcf6d2019a86438"
    if "K" in labels:
        return "4c3b8e6e513a7910c2361a1451ae7404e1567753a72236afc73614eec5ffb1fd"
    if "J" in labels:
        return "40d6803647484d1cf412766caa3046cf4ed12ad4967bab252c1b65cdc3091930"
    return "1ffb42ef0b43f2ebb96ea61d73196d538dc98da22a4b1d90745d87971f4b4faf"
