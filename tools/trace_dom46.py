"""Apply only in a clean, disposable GitHub Actions Linux checkout at V."""
import os
from pathlib import Path
import subprocess
import sys

PIN = "bc814c5513e34ce88f1eb15756bf1b88374352f0"
if os.getenv("RUNNER_ENVIRONMENT") != "github-hosted" or sys.platform != "linux":
    raise SystemExit("Hosted Linux only")
if subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() != PIN:
    raise SystemExit("Unexpected parent")

moz = Path("js/servo/mozjs/src")
servo = Path("engine/servo-script")
lib, fn = moz / "lib.rs", moz / "engine/function.rs"
node, ce = servo / "dom/node/node.rs", servo / "dom/node/customelementregistry.rs"
thread, perf = servo / "event_loop/script_thread.rs", servo / "dom/performance/performance.rs"
paths = [lib, fn, node, ce, thread, perf]
subprocess.run(["git", "diff", "--quiet", "HEAD", "--", *paths], check=True)
src = {p: p.read_text(encoding="utf8") for p in paths}


def edit(p, a, b, expected=1):
    n = src[p].count(a)
    if n != expected:
        raise SystemExit(f"Expected {expected} matches, found {n} in {p} for {a!r}")
    src[p] = src[p].replace(a, b)


def before(p, key, snippet):
    edit(p, key, snippet + "\n" + key)


def after(p, key, snippet):
    edit(p, key, key + "\n" + snippet)


src[lib] += "\n" + Path(__file__).with_name("dom46.rs").read_text(encoding="utf8")
after(thread, "    ) -> (Rc<ScriptThread>, js::context::JSContext) {",
      "        js::dom46::setup(|| (CrossProcessInstant::now() - CrossProcessInstant::epoch()).whole_nanoseconds() as u64);")
# Same native clock and lossless endpoints as the display-list replay.
before(perf, "        // Step 1. Run the PerformanceMark constructor and let entry be the newly created object.",
       "        js::dom46::cut();")
before(perf, "        // Step 1. If startOrMeasureOptions is a PerformanceMeasureOptions object and at least one of start,",
       "        js::dom46::cut();")
key = "        // Step 12. Return entry.\n        Ok(entry)\n    }\n\n    /// <https://w3c.github.io/user-timing/#dom-performance-clearmeasures>"
before(perf, key, r"""        let ns39 = |t: CrossProcessInstant| (t - CrossProcessInstant::epoch()).whole_nanoseconds();
        let _ = std::io::Write::write_all(&mut std::io::stderr().lock(),
            format!("MEASURE39 {} {} {} {}\n", std::process::id(), ns39(self.time_origin),
                    ns39(start_time), ns39(end_time)).as_bytes());""")
edit(perf, "        since_unix_epoch(self.time_origin).to_dom_high_res_time_stamp()",
     r"""        let wall39 = since_unix_epoch(self.time_origin);
        let _ = std::io::Write::write_all(&mut std::io::stderr().lock(),
            format!("ORIGIN39 {} {} {}\n", std::process::id(),
                    (self.time_origin - CrossProcessInstant::epoch()).whole_nanoseconds(),
                    wall39.whole_nanoseconds()).as_bytes());
        let _ = std::io::Write::write_all(&mut std::io::stderr().lock(),
            format!("STREAM46 {} {} {}\n", std::process::id(),
                    (self.time_origin - CrossProcessInstant::epoch()).whole_nanoseconds(),
                    js::dom46::id()).as_bytes());
        wall39.to_dom_high_res_time_stamp()""")

# Begin before JS value/frame setup, including the cold method vector path.
for k, suffix in enumerate(("_getter", "_setter", "_method", "")):
    start = src[fn].index("fn call_native" + suffix + "<'scope>(")
    i = src[fn].index(") -> Result<f::Value<'scope>, f::Error> {", start)
    end = src[fn].index("\n", i)
    src[fn] = src[fn][:end] + f"\n    let obs46 = crate::dom46::Call::enter({k});" + src[fn][end:]
for f, count in (("invoke_native", 5), ("call_native_method_many", 1)):
    after(fn, "fn " + f + "<'scope>(", "    obs46: crate::dom46::Call,")
    edit(fn, f + "(a, callee, native,", f + "(obs46, a, callee, native,", count)
key = "    let ok = unsafe { native(cx.as_raw(), argc, frame.vp) };"
edit(fn, key, "    let before46 = obs46.stamp();\n" + key + "\n    let after46 = obs46.stamp();")
edit(fn, "    if ok {\n        // Read through the pointer", "    let value46 = if ok {\n        // Read through the pointer")
edit(fn, "        Err(cx.failure())\n    }\n}",
     """        Err(cx.failure())
    };
    obs46.finish(before46, after46, elsewhere, ok);
    value46
}""")
before(fn, "    let r = with_arguments(args, |argv| cx.scope().call_safe(fun, this, argv));",
       "    crate::dom46::jsapi(false);")
before(fn, "    let r = with_arguments(args, |argv| cx.scope().construct(fun, argv, target));",
       "    crate::dom46::jsapi(true);")

# Counters in existing branches only. No extra DOM reads or changes to root lifetimes.
key = "            parent.add_child(cx, MoveOrInsert::Insert, kid, child);"
edit(node, key, "            let mut obs46 = js::dom46::Insert::begin();\n" + key + "\n            obs46.added();")
after(node, "            if kid.is::<CharacterData>() {", "                obs46.finish(4);")
key = "                    continue;\n                }\n                // Descendants of a detached subtree need only the upgrade"
before(node, key, "                    obs46.finish(5);")
key = "                continue;\n            }\n            // Sanderling: fast path for a single connected leaf"
before(node, key, "                obs46.finish(7);")
key = "                continue;\n            }\n            // Sanderling: traverse unrooted to avoid per-node GC roots"
before(node, key, "                obs46.finish(6);")
for arg in ("cx.no_gc()", "no_gc"):
    key = f"                for descendant in kid.traverse_preorder_unrooted({arg}, ShadowIncluding::Yes) {{"
    edit(node, key, "                obs46.scan();\n" + key + "\n                    obs46.visits += 1;")
before(ce, "    // Step 1. Let definition be the result of looking up a custom element\n    // definition given element's custom element registry, element's namespace,",
       "    js::dom46::lookup();")
for field, key in (
    ("scoped", "                                    registry\n                                        .add_scoped_document(&element.owner_document_unrooted(no_gc));"),
    ("scoped", "                        custom_element_registry\n                            .add_scoped_document(&shadow_root.owner_document_unrooted(no_gc));"),
    ("reactions", "                            custom_reaction_elements\n                                .get_or_insert_default()"),
    ("post", "                        static_node_list\n                            .get_or_insert_default()\n                            .push(Dom::from_ref(&**descendant));"),
):
    before(node, key, " " * (len(key) - len(key.lstrip())) + "obs46." + field + " += 1;")
before(node, "            if let Some(elements) = custom_reaction_elements {", "            obs46.finish(9);")
for p, text in src.items():
    p.write_text(text, encoding="utf8")
