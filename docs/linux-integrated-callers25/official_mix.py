"""Read both production cohorts. Run as official_mix.py work/servo46 work/gap47."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import geometric_mean, mean
from zipfile import ZipFile
from hashlib import sha256
import csv, json, math, sys

from review_gap47 import SP, require

EXE = "a7d8fc77f4900a5897d4f9ca1550afc2c3ee73739d8ca6e76ad19dc6ef1b4940"
DIGEST = [
    "f1b04024c186b93cbd430429971a386dfce53e560dab13cb43c43c38b99ab00e",
    "1a8dab0525534e2121c24ce7f88780669fc2f7f99e97639ba7749c6c4705a6c4",
    "694bfcf0117483cbc63503fb74035e4529560232b197f8cfc9242c755215cfcd",
]
FOUR = [
    "cc7e64213624fb7ce8b30b942bf884ec867fe6bb93073bfb04052f3b7c813169",
    "10d1ba7d3ffde473dcf310586dee7c70394cfd8d9fea4a0052b980b876402258",
    "2d7f2f3b2cf1c014420b48c5549fd6962035dacf400473f2b0e458d3141dad49",
    "a28136df5e8def1aa1e72e4b2ad1f6db0245a5cfeaf7b0ef71aa77e5e114b100",
]


def study(root, dest, label, stem, digests, run, hosts):
    fractions, sensitivity = Counter(), Counter()
    phases, groups = defaultdict(Counter), defaultdict(Counter)
    cells = []
    sessions = 2*len(digests)
    jobs=json.loads((root/"hosted/jobs.json").read_text())["jobs"]
    for h, digest in enumerate(digests):
        path = root/"receipts"/f"{stem}-speed-{h}.zip"
        require(sha256(path.read_bytes()).hexdigest()==digest, "Unexpected speed receipt")
        runner, = [j["runner_id"] for j in jobs if j["run_id"]==run and j["name"].endswith(f"(speed-{h})")]
        with ZipFile(path) as z:
            meta=json.loads(z.read("job.json"))
            require(int(meta["run"])==run and meta["block"]==f"speed-{h}", "Unexpected job")
            runs = [name.removesuffix("/score.json") for name in z.namelist() if name.endswith("-V/score.json")]
            require(len(runs)==2, "Missing session")
            for path in runs:
                first=len(cells)
                info = json.loads(z.read(path+"/score.json"))
                require(info["sha256"]==EXE and info["revision"]==SP, "Wrong configuration")
                rows = json.loads(z.read(path+"/raw.json"))
                total_score = sum(x["score"] for x in rows)
                require(len(rows)==10 and math.isclose(info["score"],total_score/10), "Wrong score")
                for i,row in enumerate(rows):
                    suites = row["tests"]
                    totals = [s["total"] for s in suites.values()]
                    require(len(totals)==20 and math.isclose(row["score"],1000/geometric_mean(totals)), "Totals")
                    require(sum(len(s["tests"]) for s in suites.values())==58, "Actions")
                    by_phase = Counter()
                    for s, suite in suites.items():
                        actions=suite["tests"]
                        require(math.isclose(suite["total"],sum(a["total"] for a in actions.values())), "Suite")
                        for a, action in actions.items():
                            times=action["tests"]
                            require(set(times)=={"Sync","Async"} and min(times.values())>=0 and
                                    math.isclose(action["total"],sum(times.values())), "Action")
                            for name,ms in times.items():
                                pct=100*ms/(suite["total"]*20*sessions*10)
                                fractions[s,a,name]+=pct
                                sensitivity[s,a,name]+=pct*10*row["score"]/total_score
                                phases[s][name]+=pct
                                groups["first" if i==0 else "later"][name]+=pct
                                by_phase[s,name]+=ms
                    cells.append(by_phase)
                def hold(p):
                    return mean(1000/geometric_mean(v for (s,n),v in c.items() if n==p) for c in cells[first:])
                sync=mean(100*x[s,"Sync"]/(x[s,"Sync"]+x[s,"Async"]) for x in cells[first:] for s in suites)
                hosts.append((run,runner,path,info["score"],sync,100-sync,hold("Async"),hold("Sync")))
    require(math.isclose(sum(fractions.values()),100), "Mix")
    dest.mkdir(exist_ok=True)
    with (dest/f"official-actions-{label}.csv").open("w",newline="") as out:
        w=csv.writer(out)
        w.writerow(["suite","action","phase","suite_wall_pct","score_elasticity_pct"])
        for key,x in fractions.most_common():
            w.writerow([*key,x,sensitivity[key]])
    print(run, "Measured mix, in percentage points of all suite-time fractions")
    for group,parts in groups.items():
        print(group,dict(parts))
    print("equal suite and iteration", {p:sum(r[p] for r in phases.values()) for p in ["Sync","Async"]})
    print("local score elasticity", {p:sum(x for (s,a,n),x in sensitivity.items() if n==p) for p in ["Sync","Async"]})
    for k,x in sorted(phases.items(),key=lambda r:-r[1]["Sync"]):
        print(k, round(20*x["Sync"],1))
    for phase in ("Async","Sync"):
        remaining = [1000/geometric_mean(v for (s,n),v in c.items() if n==phase) for c in cells]
        print("Algebraic ceiling holding",phase,"fixed and deleting the other phase",mean(remaining),
              "session range", min(mean(remaining[i:i+10]) for i in range(0,len(cells),10)),
              max(mean(remaining[i:i+10]) for i in range(0,len(cells),10)))


def main(root,dest):
    hosts=[]
    study(root/"three",dest,"three","linux-servo-text-boundaries-p25",DIGEST,53000167711,hosts)
    study(root,dest,"four","linux-servo-pr20-pr9-p25",FOUR,53000891202,hosts)
    require(len(set(x[1] for x in hosts))==7,"Expected seven runners")
    with (dest/"official-sessions.csv").open("w",newline="") as out:
        w=csv.writer(out)
        w.writerow(["run","runner","session","score","sync_pct","async_pct","delete_sync","delete_async"])
        w.writerows(hosts)
    with (dest/"official-hosts.csv").open("w",newline="") as out:
        w=csv.writer(out)
        w.writerow(["run","runner","sync_pct","async_pct","delete_sync","delete_async"])
        for run,runner in sorted({x[:2] for x in hosts}):
            pair=[x for x in hosts if x[:2]==(run,runner)]
            require(len(pair)==2,"Expected two sessions")
            w.writerow([run,runner,*(mean(x[k] for x in pair) for k in range(4,8))])


if __name__=="__main__":
    main(*map(Path,sys.argv[1:3]))
