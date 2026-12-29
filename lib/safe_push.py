"""Local Git automation. No remote writes until a schedule is explicitly started."""
from __future__ import annotations
import base64
import collections
from contextlib import contextmanager
import dataclasses
import datetime as dt
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import threading
from urllib.parse import urlsplit

class PushError(RuntimeError):
    pass

@dataclasses.dataclass(frozen=True)
class Target:
    folder: str
    branch: str
    remote: str
    push_remote: str

@dataclasses.dataclass(frozen=True)
class Change:
    code: str
    path: str
    old: str = ""

LABELS = {"A":"新增", "M":"修改", "D":"刪除", "R":"重新命名", "C":"複製", "T":"類型變更", "U":"衝突"}
SECRET_PATTERNS = (
    re.compile(rb"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(rb"gh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(rb"sk-(?:proj-)?[A-Za-z0-9_-]{24,}"),
    re.compile(rb"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    re.compile(rb"AKIA[A-Z0-9]{16}"),
)
PRIVATE_EXT = {".pem",".key",".p12",".pfx",".wav",".m4a",".mp3",".flac",".ogg",".aiff",".aac",".mp4",".mov",".pt",".pth",".gguf",".safetensors",".ckpt",".onnx",".bin",".db",".sqlite",".sqlite3"}
PRIVATE_DIRS = {".autopush",".ssh",".aws",".venv","venv","node_modules","__pycache__","data","dataset","datasets","recordings","audio","training_data","checkpoints"}
MAX_BYTES = 20 * 1024 * 1024
HISTORY_LOCK = threading.Lock()

def _env(username="", token="", remote=""):
    env = os.environ.copy()
    # Ignore Git context inherited from the parent process; target the selected repo only.
    for key in list(env):
        if key in {"GIT_DIR","GIT_WORK_TREE","GIT_INDEX_FILE","GIT_COMMON_DIR","GIT_PREFIX","GIT_CONFIG_COUNT","GIT_CONFIG_PARAMETERS"} or key.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_")):
            env.pop(key,None)
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never")
    # Credential only via a scoped process environment, never a command-line URL.
    # A supplied token is sent only to the verified exact HTTPS GitHub host.
    if token and remote.startswith("https://github.com/"):
        basic = base64.b64encode((username or "x-access-token").encode()+b":"+token.encode()).decode()
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.https://github.com/.extraHeader", GIT_CONFIG_VALUE_0="Authorization: Basic "+basic)
    return env

def git(folder, *args, credentials=None, remote="", timeout=120, check=True):
    user, token = credentials or ("","")
    try:
        result = subprocess.run(["git","-C",str(folder),"--literal-pathspecs",*args], capture_output=True, env=_env(user,token,remote), timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PushError(f"Git 無法執行或逾時 ({args[0]})") from exc
    if check and result.returncode:
        # Do not persist Git stderr or command URLs that could contain credentials.
        raise PushError(f"git {args[0]} 失敗（代碼 {result.returncode}）；請確認網路、分支、Git 設定或權限。")
    return result

def _decode(b):
    return os.fsdecode(b)

def _out(folder,*args,**kw):
    return _decode(git(folder,*args,**kw).stdout).strip()

def _github_url(url):
    if re.fullmatch(r"git@github\.com:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",url):
        return True
    try:
        u=urlsplit(url)
        return u.scheme in {"https","ssh"} and u.hostname=="github.com" and u.port in {None,22,443} and not u.password and (u.username is None or (u.scheme=="ssh" and u.username=="git")) and not u.query and not u.fragment and bool(re.fullmatch(r"/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",u.path))
    except ValueError:
        return False

def identify(folder, allow_local=False):
    folder=str(Path(folder).resolve(strict=True))
    root=_out(folder,"rev-parse","--show-toplevel")
    if Path(root).resolve()!=Path(folder):
        raise PushError("請選擇 Git 專案根目錄，不是上層或子目錄。")
    branch=_out(folder,"symbolic-ref","--quiet","--short","HEAD")
    if not branch:
        raise PushError("未選擇有效分支。")
    git(folder,"rev-parse","--verify","HEAD")
    fetch=_out(folder,"remote","get-url","origin")
    push=_out(folder,"remote","get-url","--push","--all","origin").splitlines()
    if len(push)!=1 or (not allow_local and (not _github_url(fetch) or not _github_url(push[0]))):
        raise PushError("origin 必須是唯一、無內嵌密碼的 GitHub 遠端。")
    if not fetch or not push[0] or fetch!=push[0]:
        raise PushError("讀取與推送遠端不同，請先人工確認。")
    # Don't interfere with ongoing merge/rebase/cherry-pick.
    for marker in ("MERGE_HEAD","CHERRY_PICK_HEAD","REVERT_HEAD","rebase-merge","rebase-apply","sequencer"):
        path=_out(folder,"rev-parse","--git-path",marker)
        if (Path(folder)/path).exists():
            raise PushError("Git 正在合併、重定基底或其他操作，已暫停。")
    return Target(folder,branch,fetch,push[0])

def status(folder):
    raw=git(folder,"status","--porcelain=v1","-z","--untracked-files=all","--ignore-submodules=none").stdout
    fields=raw.split(b"\0"); out=[]; i=0
    while i<len(fields) and fields[i]:
        item=fields[i]; i+=1
        xy=item[:2].decode("ascii"); path=_decode(item[3:]); old=""
        if "R" in xy or "C" in xy:
            if i>=len(fields): raise PushError("git status 格式異常。")
            old=_decode(fields[i]); i+=1
        if xy in {"DD","AU","UD","UA","DU","AA","UU"} or "U" in xy:
            code="U"
        elif xy=="??": code="A"
        elif "D" in xy: code="D"
        elif "R" in xy: code="R"
        elif "C" in xy: code="C"
        elif "A" in xy: code="A"
        elif "T" in xy: code="T"
        else: code="M"
        out.append(Change(code,path,old))
    return out

def staged(folder):
    items=git(folder,"diff","--cached","--name-status","-z","-M").stdout.split(b"\0")
    out=[]; i=0
    while i<len(items) and items[i]:
        code=items[i][:1].decode("ascii"); i+=1
        path=_decode(items[i]); i+=1
        old=""
        if code in {"R","C"}:
            old=path; path=_decode(items[i]); i+=1
        out.append(Change(code,path,old))
    return out

def _printable(path):
    return path.replace("\n","\\n").replace("\r","\\r").replace("\t","\\t")

def numstat(folder, from_index=False):
    args = ("--cached",) if from_index else ("HEAD",)
    fields=git(folder,"diff",*args,"--numstat","-z","-M").stdout.split(b"\0")
    result={}; i=0
    while i<len(fields) and fields[i]:
        parts=fields[i].split(b"\t",2); i+=1
        if len(parts)!=3: raise PushError("Git 行數統計格式異常。")
        add,remove,path=parts
        if not path:
            if i+1>=len(fields): raise PushError("Git 重新命名統計格式異常。")
            path=fields[i+1]; i+=2
        result[_decode(path)]="二進位" if add==b"-" or remove==b"-" else f"+{int(add)} / -{int(remove)} 行"
    return result

def summary(changes, stats=None):
    stats=stats or {}
    counts=collections.Counter(x.code for x in changes)
    title=dt.date.today().isoformat()+" auto commit"
    if not changes: return title,"無檔案變更"
    bydir=collections.Counter(str(PurePosixPath(x.path).parent) for x in changes)
    lines=["變更統計："+ "、".join(f"{LABELS.get(k,k)} {n}" for k,n in sorted(counts.items())),
           "資料夾分布："+ "、".join(f"{_printable(k)} ({v})" for k,v in sorted(bydir.items()))]
    for key, name in LABELS.items():
        matching=[x for x in changes if x.code==key]
        if matching:
            lines.append(f"\n{name}：")
            lines.extend("- "+(_printable(x.old)+" → " if x.old else "")+_printable(x.path)+(f"（{stats[x.path]}）" if x.path in stats else "") for x in matching)
    return title,"\n".join(lines)

def _private_path(path):
    p=PurePosixPath(path); name=p.name.lower()
    return (any(part.lower() in PRIVATE_DIRS for part in p.parts[:-1]) or p.suffix.lower() in PRIVATE_EXT
            or name==".env" or name.startswith(".env.") or name in {"id_rsa","id_ed25519","credentials.json","config.local.json"}
            or "secret" in name or "credential" in name)

def inspect(folder,changes,from_index=False):
    reasons=[]
    for c in changes:
        if c.code=="U":
            reasons.append((c.path,"未解決衝突")); continue
        if any(_private_path(x) for x in (c.path,c.old) if x):
            reasons.append((c.path,"可能為私密資料、訓練資料、模型或憑證")); continue
        if c.code=="D": continue
        if c.code=="T":
            reasons.append((c.path,"檔案類型變更，需人工確認")); continue
        if from_index:
            entry=git(folder,"ls-files","--stage","-z","--",c.path).stdout
            if not entry.startswith((b"100644 ",b"100755 ")):
                reasons.append((c.path,"非一般檔案或子模組")); continue
            size=int(_out(folder,"cat-file","-s",":"+c.path))
            if size>MAX_BYTES:
                reasons.append((c.path,"大於 20 MiB")); continue
            data=git(folder,"cat-file","blob",":"+c.path).stdout
        else:
            path=Path(folder)/c.path
            if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(Path(folder).resolve()):
                reasons.append((c.path,"非一般檔案或符號連結")); continue
            if path.stat().st_size>MAX_BYTES:
                reasons.append((c.path,"大於 20 MiB")); continue
            data=path.read_bytes()
            if len(data)>MAX_BYTES:
                reasons.append((c.path,"大於 20 MiB")); continue
        if any(pattern.search(data) for pattern in SECRET_PATTERNS):
            reasons.append((c.path,"內容疑似含憑證"))
    return reasons

def preview(folder):
    target=identify(folder)
    changes=status(target.folder)
    reasons=inspect(target.folder,changes)+inspect(target.folder,staged(target.folder),True)
    title,desc=summary(changes,numstat(target.folder))
    return target, title, desc, sorted(set(reasons))

def _blocked(reasons):
    if reasons:
        raise PushError("已阻擋自動推送：\n"+"\n".join(f"{_printable(p)}：{why}" for p,why in sorted(set(reasons))))

@contextmanager
def repo_lock(folder):
    common = Path(folder)/_out(folder,"rev-parse","--git-common-dir")
    lock = common/"autopush.lock"
    with open(lock,"a+b") as file:
        file.seek(0,os.SEEK_END)
        if file.tell()==0:
            file.write(b"0");file.flush()
        file.seek(0)
        if os.name=="nt":
            import msvcrt
            try: msvcrt.locking(file.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc: raise PushError("另一個 AutoPush 正在處理此專案。") from exc
        else:
            import fcntl
            try: fcntl.flock(file.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as exc: raise PushError("另一個 AutoPush 正在處理此專案。") from exc
        try:
            yield
        finally:
            if os.name=="nt":
                file.seek(0); msvcrt.locking(file.fileno(),msvcrt.LK_UNLCK,1)
            else:
                fcntl.flock(file.fileno(),fcntl.LOCK_UN)

def execute(target,credentials=("",""),stop_event=None,allow_local=False):
    """Do not change remote config, create branches, force-push or merge."""
    with repo_lock(target.folder):
        return _execute_locked(target,credentials,stop_event,allow_local)

def _execute_locked(target,credentials,stop_event,allow_local):
    folder=target.folder
    if identify(folder,allow_local)!=target:
        raise PushError("專案分支或遠端已變更，請重新確認排程。")
    changes=status(folder); title,desc=summary(changes,numstat(folder))
    if stop_event and stop_event.is_set(): return "cancelled",title,desc
    if not changes:
        return "skipped",title,desc
    _blocked(inspect(folder,changes)+inspect(folder,staged(folder),True))
    head=_out(folder,"rev-parse","HEAD")
    remote_ref="refs/heads/"+target.branch
    remote_head=_out(folder,"ls-remote","--heads","origin",remote_ref,credentials=credentials,remote=target.remote)
    if not remote_head or remote_head.split()[0]!=head:
        raise PushError("遠端分支未建立或本機與遠端不一致；請人工同步後再排程，不自動合併或推送既有提交。")
    if stop_event and stop_event.is_set(): return "cancelled",title,desc
    git(folder,"add","-A")
    changes=staged(folder); title,desc=summary(changes,numstat(folder,True))
    _blocked(inspect(folder,changes,True))
    if not changes: return "skipped",title,desc
    if stop_event and stop_event.is_set():
        return "cancelled",title,desc+"\n已進入暫存區，未提交。"
    if identify(folder,allow_local)!=target or _out(folder,"rev-parse","HEAD")!=head:
        raise PushError("分支、遠端或 HEAD 已變更，已停止；暫存區請人工確認。")
    approved_tree=_out(folder,"write-tree")
    git(folder,"commit","-m",title,"-m",desc)
    new_head=_out(folder,"rev-parse","HEAD")
    if _out(folder,"rev-parse",new_head+"^{tree}")!=approved_tree or _out(folder,"rev-parse",new_head+"^")!=head:
        return "committed_only",title,desc+"\n提交內容被其他操作或 hook 更改，未推送，請人工確認。"
    if stop_event and stop_event.is_set():
        return "committed_only",title,desc+"\n本機提交 "+new_head[:12]+"；已取消推送。"
    if identify(folder,allow_local)!=target:
        return "committed_only",title,desc+"\n本機提交 "+new_head[:12]+"；目標已改變。"
    try:
        # Pin the exact committed object, not a potentially changed HEAD.
        git(folder,"push","origin",new_head+":"+remote_ref,credentials=credentials,remote=target.push_remote)
    except PushError:
        return "committed_only",title,desc+"\n本機已提交 "+new_head[:12]+"，推送未確認；請人工確認遠端後再推送，避免覆蓋。"
    return "success",title,desc+"\n提交："+new_head[:12]
