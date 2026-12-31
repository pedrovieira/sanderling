"""Unscored, hosted Linux only. Instrument a disposable, clean C checkout before building."""
import os
from pathlib import Path
import re
import subprocess
import sys

PIN = "79597cf8dd7ac50d1ebefc7d9dffbdb3da83ee7d"
api = Path("engine/servo-layout-api/lib.rs")
layout = Path("engine/servo-layout/layout_impl.rs")
paint = Path("engine/servo-layout/display_list/mod.rs")
perf = Path("engine/servo-script/dom/performance/performance.rs")
paths = [api, layout, paint, perf]

if os.getenv("RUNNER_ENVIRONMENT") != "github-hosted" or sys.platform != "linux":
    raise SystemExit("Disposable GitHub-hosted Linux checkout required")
if subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip() != PIN:
    raise SystemExit("Expected C " + PIN)
subprocess.run(["git", "diff", "--quiet", "HEAD", "--", *paths], check=True)
src = {p: p.read_text(encoding="utf8") for p in paths}


def edit(p, key, replacement):
    if src[p].count(key) != 1:
        raise SystemExit(f"Expected one {key!r} in {p}")
    src[p] = src[p].replace(key, replacement)


def before(key, code):
    edit(layout, key, code + "\n" + key)


def after(key, code):
    edit(layout, key, key + "\n" + code)


# Preserve the monotonic endpoints before DOM exposure rounds them to 10 us.
# No names, benchmark-specific predicates or changes to measure creation.
key = "        // Step 12. Return entry.\n        Ok(entry)\n    }\n\n    /// <https://w3c.github.io/user-timing/#dom-performance-clearmeasures>"
edit(perf, key, """        let ns39 = |t: CrossProcessInstant| (t - CrossProcessInstant::epoch()).whole_nanoseconds();
        let _ = std::io::Write::write_all(&mut std::io::stderr().lock(),
            format!("MEASURE39 {} {} {} {}\\n", std::process::id(), ns39(self.time_origin),
                    ns39(start_time), ns39(end_time)).as_bytes());
""" + key)
key = "        since_unix_epoch(self.time_origin).to_dom_high_res_time_stamp()"
edit(perf, key, """        let wall39 = since_unix_epoch(self.time_origin);
        let _ = std::io::Write::write_all(&mut std::io::stderr().lock(),
            format!("ORIGIN39 {} {} {}\\n", std::process::id(),
                    (self.time_origin - CrossProcessInstant::epoch()).whole_nanoseconds(),
                    wall39.whole_nanoseconds()).as_bytes());
        wall39.to_dom_high_res_time_stamp()""")

edit(api, "pub struct ReflowStatistics {", """pub struct ReflowStatistics {
    /// Diagnostic counts of clean visits, visible text visits and clean visible text visits.
    pub visits39: [u32; 3],""")
edit(paint, "FragmentStatus::Clean => {},",
     "FragmentStatus::Clean => builder.reflow_statistics.visits39[0] += 1,")
# Capture the outcome of the existing status match before it clears any dirty status.
key = "fragment.base.visit_fragment(self);"
site = src[paint].index(key, src[paint].index("    fn visit_text("))
src[paint] = (src[paint][:site] +
              "let prior39 = self.reflow_statistics.visits39[0];\n        " + src[paint][site:])
key = "Fragment::build_display_list_for_text_fragment(fragment, self, state, &line_box_rect);"
edit(paint, key, """self.reflow_statistics.visits39[1] += 1;
        let clean39 = self.reflow_statistics.visits39[0] != prior39;
        self.reflow_statistics.visits39[2] += clean39 as u32;
        """ + key)

after("pub struct LayoutThread {", "    trace39: RefCell<Trace39>,")
after("need_new_display_list: Cell::new(false),", "            trace39: Default::default(),")
src[layout] += r'''
fn clock39() -> u64 {
    use servo_base::cross_process_instant::CrossProcessInstant as Clock;
    (Clock::now() - Clock::epoch()).whole_nanoseconds() as u64
}

#[derive(Default)]
struct Trace39 {
    id: u64, seq: u64, req: u64, epoch: u32, goal: u8, skip: bool,
    gen39: [u64; 4], rows: String,
}

impl Trace39 {
    fn flush(&mut self) {
        if !self.rows.is_empty() {
            let _ = std::io::Write::write_all(&mut std::io::stderr().lock(), self.rows.as_bytes());
            self.rows.clear();
        }
    }
    fn record(&mut self, kind: &str, timer: Option<u64>, fields: &[u64]) {
        use std::fmt::Write as _;
        use std::sync::atomic::AtomicU64;
        static NEXT: AtomicU64 = AtomicU64::new(1);
        let end = clock39();
        let ns = timer.map_or(0, |t| end - t);
        if self.id == 0 { self.id = NEXT.fetch_add(1, Ordering::Relaxed); }
        self.seq += 1;
        match kind {
            "style" => self.gen39[0] += 1,
            "full" | "local" => self.gen39[1] += 1,
            "stack" => self.gen39[2] += 1,
            "send" => self.gen39[3] += 1,
            _ => (),
        }
        let req = if self.goal == 0 { 0 } else { self.req };
        let _ = writeln!(self.rows, "LIST39 {} {} {} {} {} {} {} {} {} {:?} {:?}",
            std::process::id(), self.id, self.seq, req, self.epoch, self.goal,
            kind, end, ns, self.gen39, fields);
        if self.rows.len() >= 3072 || (kind == "request" && self.goal <= 2) {
            self.flush();
        }
    }
}
impl Drop for Trace39 {
    fn drop(&mut self) {
        if self.id != 0 { self.record("close", None, &[]); }
        self.flush();
    }
}
impl LayoutThread {
    fn event39(&self, kind: &str, timer: Option<u64>, fields: &[u64]) {
        self.trace39.borrow_mut().record(kind, timer, fields);
    }
    fn flags39(&self) -> u64 {
        (self.need_new_stacking_context_tree.get() as u64)
            | ((self.need_new_display_list.get() as u64) << 1)
            | ((self.needs_whole_display_list.get() as u64) << 2)
            | ((self.has_new_opacities.get() as u64) << 3)
            | ((self.fragment_tree.borrow().is_some() as u64) << 4)
    }
}
'''

variants = src[api].split("pub enum QueryMsg {", 1)[1].split("\n}", 1)[0]
queries = re.findall(r"^    ([A-Z]\w*)(\(\w+\))?,", variants, re.M)
if len(queries) != 20:
    raise SystemExit("Unexpected QueryMsg")
arms = "\n".join(f"                        QueryMsg::{name}{'(_)' if arg else ''} => {n},"
                 for n, (name, arg) in enumerate(queries, 3))
edit(layout, "|| with_layout_state(|| self.handle_reflow(reflow_request)),", """|| with_layout_state(|| {
                let start_flags = self.flags39();
                let reasons = reflow_request.restyle.as_ref().map_or(0, |r| r.reason.bits() as u64);
                let restyle = reflow_request.restyle.is_some() as u64;
                let goal = match &reflow_request.reflow_goal {
                    ReflowGoal::UpdateTheRendering => 1,
                    ReflowGoal::UpdateScrollNode(..) => 2,
                    ReflowGoal::LayoutQuery(q) => match q {
""" + arms + """
                    },
                };
                {
                    let mut tr = self.trace39.borrow_mut();
                    tr.req += 1;
                    tr.goal = goal;
                    tr.epoch = reflow_request.epoch.0;
                    tr.skip = false;
                }
                let t = clock39();
                let result = self.handle_reflow(reflow_request);
                let phases = result.as_ref().map_or(0, |r| r.reflow_phases_run.bits() as u64);
                let mut tr = self.trace39.borrow_mut();
                let skip = tr.skip as u64;
                tr.record("request", Some(t), &[restyle, reasons, start_flags, self.flags39(),
                    skip, result.is_some() as u64, phases]);
                tr.goal = 0;
                tr.epoch = 0;
                result
            }),""")
after("if self.can_skip_reflow_request_entirely(&reflow_request) {",
      "            self.trace39.borrow_mut().skip = true;")

# The five dirty setters in C, including setters outside a reflow.
dirty = "self.need_new_display_list.set(true);"
pieces = src[layout].split(dirty)
if len(pieces) != 6:
    raise SystemExit("Unexpected display invalidation sites")
src[layout] = pieces[0] + "".join(
    f'self.event39("{cause}", None, &[]);\n        {dirty}' + rest
    for cause, rest in zip(("caret", "external", "highlight", "top", "damage"), pieces[1:]))
after("// Clear layout trees.", '        self.event39("reset", None, &[]);')
after("// Send empty display list.", '        self.event39("empty", None, &[]);')
after("tree.paint_info.scroll_tree.set_transforms(&moves);",
      '                    self.event39("retain", None, &[]);')
after("let new_moves = std::mem::take(&mut *self.new_moves.borrow_mut());",
      "        let move_count39 = new_moves.len() as u64;")
before("                self.need_new_display_list.set(false);\n                self.has_new_opacities.set(true);",
       '                self.event39("moves", None, &[move_count39]);')
before("            self.has_new_opacities.set(false);\n            // What this asks for",
       '            self.event39("frame", None, &[]);')

traverse = "dirty_root = driver::traverse_dom(&recalc_style_traversal, token, rayon_pool).as_node();"
edit(layout, traverse, "let t39 = clock39();\n            " + traverse + """
            self.event39("style", Some(t39), &[device_has_changed as u64,
                have_stylesheets_affected as u64, has_selectors_affected as u64]);""")
after("let mut layout_roots = Vec::new();", "        let t39 = clock39();")
before("        if damage.contains(LayoutDamage::RebuildStackingContextTree) {",
       '        self.event39("box", Some(t39), &[damage.bits() as u64, layout_roots.len() as u64]);')
before("            if layout_roots\n                .iter()", "            let t39 = clock39();")
after(".all(|layout_root| layout_root.try_layout(&layout_context))\n            {",
      '                self.event39("local", Some(t39), &[]);')
before("            // LayoutRoot layout has failed",
       '            self.event39("failed", Some(t39), &[]);')
before("        let fragment_tree = Rc::new(if let Some(pool) = rayon_pool {",
       "        let t39 = clock39();")
after("self.replace_fragment_tree(fragment_tree);", '        self.event39("full", Some(t39), &[]);')
before("        let mut new_stacking_context_tree = StackingContextTree::new(",
       "        let t39 = clock39();")
before("        // When a new StackingContextTree is built, it contains a freshly built",
       '        self.event39("stack", Some(t39), &[]);')
edit(layout, ".map(|tree| HitTest::run(flags, tree, point))", """.map(|tree| {
                    let t39 = clock39();
                    let value = HitTest::run(flags, tree, point);
                    self.event39("hit", Some(t39), &[]);
                    value
                })""")
before("        let built_display_list = DisplayListBuilder::build(", "        let t39 = clock39();")
before("        image_resolver.forget_old_images(build_started);", """        let [clean, text, clean_text] = reflow_statistics.visits39;
        self.event39("build", Some(t39), &[
            reflow_statistics.rebuilt_fragment_count as u64,
            reflow_statistics.restyle_fragment_count as u64,
            reflow_statistics.only_descendants_changed_count as u64,
            clean as u64, text as u64, clean_text as u64,
            self.needs_whole_display_list.get() as u64, move_count39,
        ]);""")
before("        self.paint_api.send_display_list(", "        let t39 = clock39();")
before("        self.masks.borrow_mut().remove_unused();", '        self.event39("send", Some(t39), &[]);')

for p, content in src.items():
    p.write_text(content, encoding="utf8")
print("LIST39", PIN, {i: name for i, (name, _) in enumerate(queries, 3)})
