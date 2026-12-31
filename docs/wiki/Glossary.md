# Glossary

Words that this wiki and the code use without explaining them.

| Word | Meaning |
|---|---|
| **Atom** | A piece of text that exists once, so that comparing two means comparing two pointers. Names of properties are atoms |
| **Browsing context** | A place that shows pages one after the other: a tab or a frame |
| **Compartment, zone** | SpiderMonkey's words for groups of objects. Our engine has [realms](Hosting-the-Engine-in-Servo.md#realms-and-windows) and keeps the words in its interface |
| **Constellation** | Servo's thread that knows all pages, frames and histories, and connects them |
| **Deoptimization** | Leaving optimized code in the middle and rebuilding an interpreter's frame, because something that the code relied on isn't true. Ours [doesn't need it](JavaScript-Compiler.md#one-frame-for-both) |
| **Display list** | A flat description of what is to be drawn on a page |
| **DOM** | The tree of a page's elements, as scripts see it |
| **Embedder** | The program around an engine. Here, the browser in `src/` |
| **Gateway** | The code that checks what [a page's process may ask](Processes-and-Sandbox.md#the-guard-at-the-door) |
| **Global** | The object that holds a page's global variables: `window`, or a worker's `self` |
| **Inline cache** | A note at a place in a script about [which shapes it has seen](JavaScript-Compiler.md) and where their property was |
| **Isolated world** | A second global for the same document, for [an extension's scripts](Extensions.md#content-scripts-and-their-own-world) |
| **Jank, hitch** | A frame that took too long, so that movement stops for a moment |
| **JIT** | Compiling while the program runs |
| **Landlock, seccomp** | Parts of Linux by which a process gives up access to files and to system calls |
| **Layout, reflow** | Computing the position and size of all boxes |
| **LPAC** | A Windows app container with even fewer rights than usual |
| **MediaSource (MSE)** | The interface by which a script feeds a film to the browser in pieces |
| **naga** | wgpu's translator for shaders |
| **OSR** | Entering compiled code in the middle of a loop that is already running |
| **Pipeline (graphics)** | Shaders and all settings of a draw, compiled for one graphics card |
| **Pipeline (Servo)** | One page in one browsing context. Each has a `PipelineId` |
| **Preload scanner** | The first look at HTML that has arrived, to find files to fetch before the parser gets there |
| **Realm** | A set of built-in objects. Each frame has its own `Array` |
| **Seatbelt** | The sandbox of macOS |
| **Shape** | The description of which properties an object has and where they are. Also "hidden class" or "map" |
| **Site** | A registered domain, such as `example.com` for `www.example.com`. Processes are divided by site |
| **Stacking context** | A part of a page that is painted as a unit |
| **Stylo** | The style engine from Firefox, which Servo uses |
| **test262** | The official test collection for JavaScript, 54,111 tests in the version that we use |
| **Tier** | One of several ways to run the same function, from quick to start to quick to run |
| **User agent** | The line by which a browser introduces itself to a site |
| **WebRender** | The painter from Firefox, which Servo uses |
| **WebView** | What the engine offers to the browser for one tab |
| **wgpu** | A Rust library over Vulkan, Metal and Direct3D |
| **Write barrier** | A few instructions at each store of a pointer, for the garbage collector |
