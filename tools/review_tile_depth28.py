"""Verify alpha-only scratch reuse, opaque ordering, clipped overlaps and restored content."""
from hashlib import sha256
import json
import zlib

from review_combined_calls import check
import review_retained_backdrop28 as frames

FIXTURE = "870a3188f56c2f8f7e8f6c8222de0f9150f8c54ccb4a07bd36baf87dd2c06b61"
MARKERS = ("00ff00","ffff00","0000ff","00ffff","ff0000","ff00ff","00ff00")
CENTERS = ("ff0000","0000ff","0000ff","ff0000","ff0000","ff0000","ff0000")


def matches(pixels,n):
    expected=((10,10,MARKERS[n]),(60,72,"eeeeee" if n==5 else "0000ff"),(180,130,CENTERS[n]),
              (280,145,"eeeeee" if n==1 else "ff0000"),(1000,700,"eeeeee"))
    return len(pixels)==1280*900*3 and all(
        pixels[3*(1280*y+x):3*(1280*y+x+1)]==bytes.fromhex(color) for x,y,color in expected)


def verify(checked,labels):
    check(sha256(checked["depth/fixture.html"]).hexdigest()==FIXTURE,"Depth scene fixture")
    reference=None
    for label in labels:
        observed=[]
        for n in range(len(MARKERS)):
            prefix=f"depth/{label}/{n}"
            rgb=zlib.decompress(checked[prefix+".rgb.zlib"])
            jpg=checked[prefix+".jpg"]
            raw=checked[prefix+".json"]
            data=json.loads(raw)
            check(matches(rgb,n) and jpg[:2]==b"\xff\xd8" and jpg[-2:]==b"\xff\xd9","Depth scene pixels "+prefix)
            expected_order=["back","cuts","front","glass"] if n==5 else ["back","front","glass","cuts"]
            check(data["stage"]==n and data["scroll"]==[0,160 if n in (4,5) else 0] and
                  data["order"]==expected_order and data["rows"][1][4]==("hidden" if n==5 else "visible")
                  and data["rows"][2][3]==("none" if n==1 else "block") and
                  data["rows"][2][5]==("0" if n==2 else "5" if n in (3,4,5) else "3"),
                  "Depth order, visibility, or scroll "+prefix)
            observed.append((raw,sha256(jpg).hexdigest(),sha256(rgb).hexdigest()))
        check(observed[0][1:]==observed[6][1:] and len({x[2] for x in observed})==6,
              "Restored depth scene "+label)
        if reference is None:
            reference=observed
        else:
            check(observed==reference,"Opaque ordering or alpha pixels changed "+label)
    return dict(stages=len(MARKERS),labels=list(labels),rgb=[x[2] for x in reference])


def capture_page(browser,root,label):
    frames.capture_page(browser,root,label,name="depth",fixture_name="tile-depth-stages.html",
                        expected=FIXTURE,stages=len(MARKERS),matches=matches)


def capture(apps):
    frames.capture(apps,name="depth",record=capture_page,verify_frames=verify)
