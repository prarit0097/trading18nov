"""Refresh the derived appendix of the owner's research journal; keep its handwritten history."""
import argparse
from collections import defaultdict
from hashlib import sha256
from html import escape
from pathlib import Path
import re
import subprocess
from urllib.parse import quote, unquote, urlsplit

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
JOURNAL=ROOT/"ourstratergies.md"
MARKER="<!-- strategy-record:generated -->"
AUDIT=HERE.parent/"workbook-analysis-2026-12-03.md"
CHECKPOINT=HERE/"campaign-checkpoint.md"
LINK=re.compile(r"(?P<label>!?\[[^]\n]*\])\((?P<dest><[^>]+>|[^()\s]+)\)")


def tracked_files():
    names=subprocess.check_output(["git","ls-files","-z"],cwd=ROOT).decode().split("\0")
    return {ROOT/name for name in names if name}


def rel(path):
    return path.relative_to(ROOT).as_posix()


def url(path):
    return quote(rel(path),safe="/-._")


def reference(path, label=None):
    return f"[{label or path.name}]({url(path)})"


def embed(path,tracked):
    text=path.read_text(encoding="utf-8-sig").strip()
    def rebase(m):
        dest=m["dest"].strip("<>")
        parsed=urlsplit(dest)
        if parsed.scheme or parsed.netloc:
            return m[0]
        target=(path.parent/unquote(parsed.path)).resolve() if parsed.path else path
        if target not in tracked:
            # Some source notes identify local-only evidence or a superseded filename.
            # Preserve the original reference in plain text instead of offering a broken link.
            return f"{m['label'].strip('![]')} (`{dest}`, source note reference)"
        return f"{m['label']}({url(target)}"+(f"#{parsed.fragment}" if parsed.fragment else "")+")"
    text=LINK.sub(rebase,text)
    first,*body=text.splitlines()
    title=first.removeprefix("# ").strip()
    content="\n".join(body) if first.startswith("# ") else text
    # The expandable summary carries the title. Keep subheadings below the master journal's.
    content=re.sub(r"(?m)^(#{1,4}) ",lambda m:"##"+m[1]+" ",content)
    return "\n".join(["<details>",f"<summary>{escape(title)}</summary>","",
        f"Original file · {reference(path)}","",content.strip(),"","</details>"])


def render(tracked):
    files=sorted(p for p in tracked if HERE in p.parents and p.is_file())
    docs=[p for p in files if p.suffix.lower()==".md" and p!=CHECKPOINT]
    sections=["## Detailed research record","",
        "Workbook audit aur campaign chronology pehle hain. Neeche har public research note ka poora text aur original link hai. Historical checkpoints ke numbers ko jodne se double-counting ho sakti hai.",
        "",embed(AUDIT,tracked),"",embed(CHECKPOINT,tracked),""]
    buckets=defaultdict(list)
    for path in docs:
        kind="Rules and test design" if any(w in path.stem for w in ("protocol","design","registration","admission","execution-study")) else "Findings, implementation and verification"
        buckets[kind].append(path)
    for name,paths in sorted(buckets.items()):
        sections.extend([f"### {name}",""])
        for path in paths:
            sections.extend([embed(path,tracked),""])
    sections += ["## Implementation aur evidence index","",
        "Neeche har tracked public research file ki entry hai. Ek hi strategy ke source rule, script, tests aur results ko filename se milaya ja sakta hai. Badi raw files, private account journals aur credentials local rehte hain.",""]
    groups=defaultdict(list)
    for p in files:
        if p.suffix==".md": group="Research notes"
        elif p.suffix in (".py",".mjs",".ps1",".js"): group="Implementation and verification"
        elif p.suffix==".xlsx": group="Research workbook"
        else: group="Registered schedules, public observations and results"
        groups[group].append(p)
    for kind,paths in sorted(groups.items()):
        sections.extend(["<details>",f"<summary>{kind} ({len(paths)} files)</summary>",""])
        sections.extend("- "+reference(p) for p in paths)
        sections.extend(["","</details>",""])
    books=[p for p in tracked if p.name in ("stratergies.xlsx","trade1.xlsx") and p.parent.name!="backtests"]+[HERE/"strategy-research.xlsx"]
    monitored = sorted(set(files) | set(books) | {AUDIT})
    index = subprocess.check_output(["git","ls-files","--stage","-z"],cwd=ROOT).decode()
    blobs = {}
    for line in index.split("\0"):
        if line:
            metadata, name = line.split("\t",1)
            blobs[name] = metadata.split()[1]
    fingerprint = sha256("".join(f"{rel(p)} {blobs[rel(p)]}\n" for p in monitored).encode()).hexdigest()
    sections.extend(["### Evidence checkpoint","",
        "Tracked research code, public results, workbook sources aur workbook audit ke staged Git versions ka combined fingerprint. Kisi tracked source ke content mein change par journal refresh hota hai.","",
        f"<!-- strategy-evidence-sha256: {fingerprint} -->",f"SHA-256 · `{fingerprint}`",""])
    sections.extend(["### Workbook fingerprints","","In versions se results dobara match kiye ja sakte hain.","","| Workbook | SHA-256 |","|---|---|"])
    for p in sorted(books):
        sections.append(f"| {reference(p)} | `{sha256(p.read_bytes()).hexdigest()}` |")
    return "\n".join(sections).rstrip()+"\n"


def main():
    args=argparse.ArgumentParser()
    args.add_argument("--check",action="store_true")
    check=args.parse_args().check
    current=JOURNAL.read_text(encoding="utf-8-sig")
    if current.count(MARKER)!=1:
        raise SystemExit("Expected exactly one generated section marker in the journal")
    tracked=tracked_files()
    generated=current.split(MARKER)[0].rstrip()+"\n\n"+MARKER+"\n\n"+render(tracked)
    previous = subprocess.run(["git","show","HEAD:ourstratergies.md"],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    if previous.returncode==0:
        old=previous.stdout.decode("utf8")
        fingerprint_pattern=r"<!-- strategy-evidence-sha256: ([0-9a-f]{64}) -->"
        old_hash=re.search(fingerprint_pattern,old)
        new_hash=re.search(fingerprint_pattern,generated)
        if old_hash and new_hash and old_hash[1]!=new_hash[1] and old.split(MARKER)[0]==generated.split(MARKER)[0]:
            raise SystemExit("Add a dated work note with the result, evidence and decision above the generated marker.")
    if check:
        if current!=generated:
            raise SystemExit("Journal differs from current research sources or tracked file inventory")
    else:
        JOURNAL.write_text(generated,encoding="utf8",newline="\n")
    print("Journal checked" if check else "Journal updated")

if __name__=="__main__":
    main()
