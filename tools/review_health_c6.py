"""Read-only scoring of the frozen Bebop replay and separate match build references."""
from pathlib import Path
import json
from statistics import mean
from itertools import groupby

DATA = Path("data/perception")
REPORTS = Path("data/validation/perception")
OUT = REPORTS / "c6"


def read(path):
    return json.loads(path.read_bytes())


def score():
    audit = read(OUT / "audit.json")
    session = audit["session"]
    labels = read(DATA / "annotations" / (session+".json"))["frames"]
    model = read(REPORTS / f"health-c45-{session}.json")
    classic = read(REPORTS / "baseline-20261221-172000.json")
    assert session == model["session"] and session not in read(DATA / "versions/health-c45/plan.json")["train"]
    rows = []
    for i,(new,old,digest) in enumerate(zip(model["frames"],classic,audit["hashes"],strict=True)):
        key = f"{i:06}"
        label = labels[key]
        assert new["frame"] == key and label["sha256"] == digest
        assert Path(old["image"]) == DATA / "raw" / session / (key+".webp")
        assert label["state"] == "visible"
        hp = label["current"]/label["maximum"]
        rows.append(dict(frame=i,hp=hp,c45=new["prediction"],classical=old["fraction"]))
    def metrics(group, name):
        errors = [(100*abs(r["hp"]-r[name]),r["frame"]) for r in group if r[name] is not None]
        return dict(returned=len(errors), mae_pp=mean(e for e,i in errors), worst_pp=max(errors)[0],
                    worst_frame=max(errors)[1], over_five_pp=sum(e>5 for e,i in errors),
                    missed=[r["frame"] for r in group if r[name] is None],
                    low_misclassified=[r["frame"] for r in group if r[name] is not None and
                                       (r["hp"]<=.2)!=(r[name]<=.2)])
    groups = dict(all_visible=rows,common=[r for r in rows if None not in r.values()],
                  low=[r for r in rows if r["hp"]<=.2],
                  common_low=[r for r in rows if r["hp"]<=.2 and None not in r.values()],
                  tab=[rows[i] for i in audit["tab"]])
    result = dict(session=session,hidden_frames=0,checkpoint=read(DATA/"models/health-c45/settings.json")["checkpoint"])
    for key,group in groups.items():
        result[key] = dict(total=len(group),c45=metrics(group,"c45"),classical=metrics(group,"classical"))
    (OUT/"health.json").write_text(json.dumps(result,indent=2))
    print(result["common"],result["low"])


def builds():
    sources = []
    for name,stamp,clocks in [("Seven","163546",["23:56","28:13"]),("Shiv","163559",["17:11","20:37"])]:
        report = read(REPORTS / f"equipment-20261221-{stamp}.json")
        assert report["player"] == name
        snapshots = []
        for tab,hold in groupby(report["frames"],key=lambda r:r["tab"]):
            if not tab:
                continue
            choices = []
            for row in hold:
                heroes = {}
                for item in row["confirmed"]:
                    if item["source"] != "tab" or item["frame_id"] != row["frame"]:
                        continue
                    hero = heroes.setdefault(item["hero"],dict(role=item["role"],items={}))
                    assert hero["role"] == item["role"]
                    hero["items"][item["slot"]] = item["item"]
                if len(heroes)==12 and heroes.get(name,{}).get("role")=="self":
                    choices.append(dict(frame=row["frame"],seconds=row["seconds"],heroes=heroes))
            if choices:
                snapshots.append(max(choices,key=lambda s:sum(len(h["items"]) for h in s["heroes"].values())))
        sources.append(dict(observed_hero=name,session=report["session"],profile="board-v3",
                            clock_at_frames_10_and_275=clocks,snapshots=snapshots))
        print(name,len(snapshots),[s["frame"] for s in snapshots])
    target = DATA/"equipment"/"late-game-builds.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(dict(scope="Observed builds only. Roles relative to the watched hero. Missing detections do not establish sales.",sessions=sources),indent=2))


if __name__ == "__main__":
    score()
    builds()
