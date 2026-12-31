/* Compare stock Inspector CPU profiles on identical pricing and report computations. */
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { createReadStream } from "node:fs";
import { appendFile, mkdir, mkdtemp, readFile, writeFile } from "node:fs/promises";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { createServer } from "node:http";
import { createServer as createSocket } from "node:net";
import { tmpdir } from "node:os";
import { join,resolve } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { gzipSync } from "node:zlib";

const host = Number(process.argv[2]);
assert(process.env.RUNNER_ENVIRONMENT === "github-hosted" && [0,1,2,3].includes(host));
const roots={W:resolve("engines/W/sanderling"),Y:resolve("engines/Y/sanderling"),M:resolve("engines/M/sanderling"),C:"/opt/google/chrome/chrome"};
const out=resolve("profiles");
await mkdir(out);
const hashes={};
for (const [key,exe] of Object.entries(roots)) {
    const hash=createHash("sha256");
    for await (const chunk of createReadStream(exe)) hash.update(chunk);
    hashes[key]=hash.digest("hex");
}
assert.equal(hashes.Y,"89445ba024e19e334d598265b0f10dfae26e6a68c0885f7120d101c12c0517dd");
assert.equal(hashes.W,"3950059e83441a9f2bad4223b75efb2b973ddc3117cc8ac8a24eca77f0b045c6");
assert.equal(hashes.M,"1e5f66a2672a4d20c78640e2f82dce31c45e7439089ba93a4fcd71f0980c482d");

class Inspector {
    constructor(socket) {
        this.socket=socket;
        this.pending=new Map();
        this.counter=0;
        socket.addEventListener("message",event=>{
            const msg=JSON.parse(event.data);
            const answer=this.pending.get(msg.id);
            if (!answer) return;
            this.pending.delete(msg.id);
            clearTimeout(answer.timeout);
            if (msg.error) answer.reject(new Error(answer.method+" "+JSON.stringify(msg.error)));
            else answer.resolve(msg.result);
        });
    }
    call(method,params={}) {
        return new Promise((resolve,reject)=>{
            const id=++this.counter;
            const timeout=setTimeout(()=>{
                this.pending.delete(id);
                reject(new Error("Timed out "+method));
            },60000);
            this.pending.set(id,{method,resolve,reject,timeout});
            this.socket.send(JSON.stringify({id,method,params}));
        });
    }
    async evaluate(expression) {
        const reply=await this.call("Runtime.evaluate",{expression,returnByValue:true});
        if(reply.exceptionDetails) throw new Error(JSON.stringify(reply.exceptionDetails));
        return reply.result.value;
    }
}

class PageTools {
    constructor(proc) {
        this.proc=proc;
        this.input=createInterface({input:proc.stdout})[Symbol.asyncIterator]();
        this.id=0;
    }
    async request(method,params,notification=false) {
        const message={jsonrpc:"2.0",method,params};
        if(!notification) message.id=++this.id;
        this.proc.stdin.write(JSON.stringify(message)+"\n");
        if(notification) return;
        const line=await this.input.next();
        assert(!line.done,"Browser tools closed their output");
        const reply=JSON.parse(line.value);
        assert.equal(reply.id,message.id);
        if(reply.error) throw new Error(JSON.stringify(reply.error));
        return reply.result;
    }
    async initialize() {
        const result=await this.request("initialize",{protocolVersion:"2025-11-25",capabilities:{},
            clientInfo:{name:"Sanderling business measurements",version:"1"}});
        await this.request("notifications/initialized",{},true);
        return result.serverInfo;
    }
    async tool(name,args) {
        const result=await this.request("tools/call",{name,arguments:args});
        assert(!result.isError,JSON.stringify(result).slice(0,500));
        return result.content[0].text;
    }
    async call(method,params) {
        assert.equal(method,"Page.navigate");
        return this.tool("open",params);
    }
    async evaluate(script) {
        const answer=await this.tool("evaluate",{script});
        return JSON.parse(answer.split("\n")[1]);
    }
}

async function openInspector(proc,port) {
    const base="http://127.0.0.1:"+port;
    let tab;
    for(let i=0;i<160 && !tab;i++){
        assert.equal(proc.exitCode,null,"Browser exited during startup");
        try {
            const tabs=await (await fetch(base+"/json/list",{signal:AbortSignal.timeout(1500)})).json();
            tab=tabs.find(t=>t.type==="page");
        } catch {}
        if (!tab) await delay(150);
    }
    assert(tab,"No page target");
    const ws=new WebSocket(tab.webSocketDebuggerUrl);
    await Promise.race([once(ws,"open"),delay(15000,null,{ref:false}).then(()=>{throw Error("Socket open timed out");})]);
    const version=await (await fetch(base+"/json/version")).json();
    return [new Inspector(ws),version.Browser];
}

async function navigate(session,url) {
    await session.call("Page.navigate",{url});
    for(let i=0;i<200;i++){
        try { if(await session.evaluate("location.href === "+JSON.stringify(url)+" && typeof runProbe === 'function'")) return; }
        catch {}
        await delay(40);
    }
    throw Error("Document did not become ready "+url);
}

const server=createServer(async (req,res)=>{
    const file=new URL(req.url,"http://127.0.0.1").pathname.slice(1);
    if (!["reports.js","pricing.js","reports.html","pricing.html"].includes(file)) {
        res.writeHead(404);res.end();return;
    }
    res.writeHead(200,{"Content-Type":file.endsWith(".js")?"text/javascript":"text/html","Cache-Control":"no-store"});
    res.end(await readFile(join("probe",file)));
});
server.listen(0,"127.0.0.1");
await once(server,"listening");
const site="http://127.0.0.1:"+server.address().port;
const visits=[];
const versions={};

async function measure(lap,label) {
    const temp=await mkdtemp(join(tmpdir(),"sanderling-inspector-"));
    const reserve=createSocket().listen(0,"127.0.0.1");
    await once(reserve,"listening");
    const port=reserve.address().port;
    await new Promise(f=>reserve.close(f));
    const flag="--remote-debugging-port="+port;
    const args=label==="C"?[flag,"--user-data-dir="+join(temp,"chrome"),"--no-first-run","--no-default-browser-check","about:blank"]:["--mcp","--show"];
    const proc=spawn(roots[label],args,{detached:true,stdio:["pipe","pipe","pipe"],
        env:{...process.env,XDG_CONFIG_HOME:join(temp,"config"),XDG_CACHE_HOME:join(temp,"cache")}});
    const closed=once(proc,"close");
    let error="";
    proc.stderr.on("data",s=>{error=(error+s.toString()).slice(-4000);});
    let session;
    try{
        let version;
        if(label==="C") {
            [session,version]=await openInspector(proc,port);
        } else {
            session=new PageTools(proc);
            version=JSON.stringify(await session.initialize());
        }
        if(versions[label]) assert.equal(versions[label],version);
        versions[label]=version;
        const pages=(host+lap)%2?["reports","pricing"]:["pricing","reports"];
        for(const page of pages){
            const modes=page==="reports"?["ordinary","batch24","clock24","batch96","clock96"]:["ordinary"];
            if((host+lap)%2) modes.reverse();
            if(label==="C") modes.push("chromeCPU");
            for(const mode of modes){
                const key=[host,lap,label,page,mode].join("-");
                await navigate(session,site+"/"+page+".html?"+key);
                const count=page==="pricing"?96:32;
                const match=/^(clock|batch)(24|96)$/.exec(mode);
                if(mode==="chromeCPU"){
                    await session.call("Profiler.enable");
                    await session.call("Profiler.start");
                }
                const expr=match?"runBatches("+count+","+match[2]+","+(match[1]==="clock")+")":"runProbe("+count+")";
                const [checked,ms,readMs=0,addMs=0]=JSON.parse(await session.evaluate(expr));
                assert(checked===count && ms>0);
                assert(mode.startsWith("clock")?(readMs>0 && addMs>0):(readMs===0 && addMs===0));
                let samples=0;
                if(mode==="chromeCPU"){
                    const {profile}=await session.call("Profiler.stop");
                    assert(Array.isArray(profile.nodes) && profile.samples.length>0 && profile.samples.length===profile.timeDeltas.length);
                    samples=profile.samples.length;
                    await writeFile(join(out,key+".json.gz"),gzipSync(JSON.stringify(profile)));
                    await session.call("Profiler.disable");
                }
                visits.push({host,lap,label,page,mode,count,ms,readMs,addMs,samples,key});
                await appendFile(join(out,"observations.jsonl"),JSON.stringify(visits.at(-1))+"\n");
                console.log(key,ms,readMs,addMs,samples);
            }
        }
    } catch(e) {
        if(proc.exitCode!==null||proc.signalCode!==null) await closed;
        console.error(label,"browser exit",proc.exitCode,proc.signalCode,"stderr",error);
        throw e;
    } finally {
        if(session?.socket) session.socket.close();
        if(label!=="C") proc.stdin.end();
        else if(proc.exitCode===null && proc.signalCode===null) proc.kill("SIGTERM");
        const finished=await Promise.race([closed.then(()=>true),delay(4000,false,{ref:false})]);
        if(!finished){
            try {process.kill(-proc.pid,"SIGKILL");} catch(e){if(e.code!=="ESRCH")throw e;}
            await closed;
        }
    }
}
try {
    const order=["WYMC","YMCW","MCWY","CWYM"][host];
    for(const lap of [0,1]) for(const label of (lap?[...order].reverse():order)) await measure(lap,label);
    await writeFile(join(out,"visits.json"),JSON.stringify({host,hashes,versions,visits},null,2));
} finally {
    server.close();
}
