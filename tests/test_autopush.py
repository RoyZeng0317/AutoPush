import subprocess, tempfile, unittest, sys
from pathlib import Path
from unittest import mock
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"lib"))
import safe_push, main

class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.remote=self.root/"remote.git"
        subprocess.run(["git","init","--bare",str(self.remote)],check=True,capture_output=True)
        self.repo=self.root/"repo"
        self.repo.mkdir()
        self.git("init","-b","main")
        self.git("config","user.name","AutoPush Test")
        self.git("config","user.email","autopush@example.invalid")
        self.write("src/main.py","print('one')\n")
        self.write("old.txt","old")
        self.git("add","-A"); self.git("commit","-m","initial")
        self.git("remote","add","origin",str(self.remote))
        self.git("push","-u","origin","main")
        self.target=safe_push.identify(self.repo,allow_local=True)
    def tearDown(self): self.tmp.cleanup()
    def git(self,*args):
        return subprocess.run(["git","-C",str(self.repo),*args],check=True,capture_output=True,text=True).stdout.strip()
    def remote_head(self):
        return subprocess.run(["git","--git-dir",str(self.remote),"rev-parse","refs/heads/main"],check=True,capture_output=True,text=True).stdout.strip()
    def write(self,name,body):
        p=self.repo/name; p.parent.mkdir(parents=True,exist_ok=True);p.write_text(body,encoding="utf-8")
    def test_changes_commit_remote_history(self):
        self.write("src/main.py","print('two')\n")
        self.write("lib/中文 檔案.py","x=1")
        self.git("mv","old.txt","new.txt")
        changes=safe_push.status(self.repo)
        _,desc=safe_push.summary(changes)
        self.assertIn("中文 檔案.py",desc)
        self.assertIn("old.txt → new.txt",desc)
        result,title,desc=safe_push.execute(self.target,allow_local=True)
        self.assertEqual(result,"success")
        self.assertIn("資料夾分布",desc)
        self.assertIn("+1 / -1 行",desc)
        self.assertIn("重新命名",desc)
        self.assertEqual(self.remote_head(),self.git("rev-parse","HEAD"))
        self.assertIn("lib/中文 檔案.py",self.git("log","-1","--format=%B"))
    def test_no_change(self):
        start=self.remote_head()
        self.assertEqual(safe_push.execute(self.target,allow_local=True)[0],"skipped")
        self.assertEqual(start,self.remote_head())
    def test_private_file_block_without_staging(self):
        self.write("data/voice.wav","synthetic")
        self.write("lib/source.py","x=2")
        with self.assertRaises(safe_push.PushError):
            safe_push.execute(self.target,allow_local=True)
        self.assertEqual(self.git("diff","--cached","--name-only"),"")
        self.assertEqual(self.git("rev-parse","HEAD"),self.remote_head())
    def test_token_pattern_block(self):
        self.write("lib/code.py","sample='ghp_"+"A"*36+"'")
        with self.assertRaises(safe_push.PushError):
            safe_push.execute(self.target,allow_local=True)
        self.assertEqual(self.git("diff","--cached","--name-only"),"")
    def test_staged_secret_block(self):
        self.write("lib/code.py","sample='ghp_"+"B"*36+"'")
        self.git("add","lib/code.py")
        self.write("lib/code.py","x=3")
        with self.assertRaises(safe_push.PushError): safe_push.execute(self.target,allow_local=True)
        self.assertIn("lib/code.py",self.git("diff","--cached","--name-only"))
    def test_ignored_secret_not_committed(self):
        self.write(".gitignore",".env\n")
        self.write(".env","PASSWORD=fictional")
        self.write("src/main.py","x=4")
        self.assertEqual(safe_push.execute(self.target,allow_local=True)[0],"success")
        self.assertNotIn(".env",self.git("ls-files"))
    def test_wrong_branch_blocks(self):
        self.git("switch","-c","elsewhere")
        self.write("src/main.py","x=5")
        with self.assertRaises(safe_push.PushError): safe_push.execute(self.target,allow_local=True)
    def test_subdir_rejected(self):
        with self.assertRaises(safe_push.PushError): safe_push.identify(self.repo/"src",allow_local=True)
    def test_remote_change_rejected(self):
        self.git("remote","set-url","origin",str(self.root/"other.git"))
        self.write("src/main.py","x=6")
        with self.assertRaises(safe_push.PushError): safe_push.execute(self.target,allow_local=True)
    def test_local_ahead_rejected(self):
        self.write("src/main.py","x=7")
        self.git("add","-A");self.git("commit","-m","manual")
        self.write("src/main.py","x=8")
        with self.assertRaises(safe_push.PushError): safe_push.execute(self.target,allow_local=True)
        self.assertNotEqual(self.remote_head(),self.git("rev-parse","HEAD"))
        self.assertEqual(self.git("diff","--cached","--name-only"),"")
    def test_deletion(self):
        (self.repo/"old.txt").unlink()
        result,_,desc=safe_push.execute(self.target,allow_local=True)
        self.assertEqual(result,"success"); self.assertIn("刪除",desc)
        self.assertNotIn("old.txt",self.git("ls-files"))
    def test_push_failure_keeps_commit(self):
        self.write("src/main.py","x=9")
        orig=safe_push.git
        def fail_push(folder,*args,**kwargs):
            if args[0]=="push": raise safe_push.PushError("test simulated push failure")
            return orig(folder,*args,**kwargs)
        with mock.patch.object(safe_push,"git",side_effect=fail_push):
            result,_,desc=safe_push.execute(self.target,allow_local=True)
        self.assertEqual(result,"committed_only");self.assertIn("本機已提交",desc)
        self.assertNotEqual(self.remote_head(),self.git("rev-parse","HEAD"))
    def test_cancel_before_staging(self):
        import threading
        ev=threading.Event();ev.set();self.write("src/main.py","x=10")
        self.assertEqual(safe_push.execute(self.target,stop_event=ev,allow_local=True)[0],"cancelled")
        self.assertEqual(self.git("diff","--cached","--name-only"),"")
    def test_repo_lock_blocks_duplicate(self):
        self.write("src/main.py","x=20")
        with safe_push.repo_lock(self.repo):
            with self.assertRaises(safe_push.PushError):
                safe_push.execute(self.target,allow_local=True)
        self.assertEqual(self.git("diff","--cached","--name-only"),"")
    def test_failed_commit_never_pushes(self):
        self.write("src/main.py","x=21")
        before=self.remote_head()
        orig=safe_push.git
        operations=[]
        def fail_commit(folder,*args,**kwargs):
            operations.append(args[0])
            if args[0]=="commit": raise safe_push.PushError("test simulated commit failure")
            return orig(folder,*args,**kwargs)
        with mock.patch.object(safe_push,"git",side_effect=fail_commit):
            with self.assertRaises(safe_push.PushError):
                safe_push.execute(self.target,allow_local=True)
        self.assertNotIn("push",operations)
        self.assertEqual(self.remote_head(),before)
    def test_target_credential_url_rejected(self):
        self.git("remote","set-url","origin","https://fictional-token@github.com/user/repo.git")
        with self.assertRaises(safe_push.PushError): safe_push.identify(self.repo)
    def test_credential_is_scoped_to_github(self):
        env=safe_push._env("fictional","fictional", "https://github.com/user/repo.git")
        self.assertEqual(env["GIT_CONFIG_KEY_0"],"http.https://github.com/.extraHeader")
        self.assertNotIn("GIT_CONFIG_VALUE_0",safe_push._env("fictional","fictional","https://other.example/"))
    def test_large_file_is_blocked(self):
        path=self.repo/"large.txt"
        with path.open("wb") as file: file.truncate(safe_push.MAX_BYTES+1)
        with self.assertRaises(safe_push.PushError): safe_push.execute(self.target,allow_local=True)
        self.assertEqual(self.git("diff","--cached","--name-only"),"")
    def test_remote_local_not_allowed_for_production(self):
        with self.assertRaises(safe_push.PushError): safe_push.identify(self.repo)
    def test_unusual_filename(self):
        self.write("lib/[a] unusual.py","x=11")
        self.assertEqual(safe_push.execute(self.target,allow_local=True)[0],"success")
        self.assertIn("lib/[a] unusual.py",self.git("ls-files"))

class Scheduler(unittest.TestCase):
    def test_wait_one_hour_then_once(self):
        event=mock.Mock()
        event.is_set.return_value=False; event.wait.return_value=False
        with mock.patch.object(main.time,"monotonic",return_value=10),mock.patch.object(main,"commit_and_push",return_value="success") as push:
            event.wait.side_effect=lambda seconds: self.assertEqual(push.call_count,0) or self.assertEqual(seconds,3600) or False
            main.auto_push_loop("repo",60,event,once=True,target=object())
            push.assert_called_once()
    def test_cancel_before_due(self):
        event=mock.Mock();event.is_set.return_value=False;event.wait.return_value=True
        with mock.patch.object(main,"commit_and_push") as push:
            main.auto_push_loop("repo",60,event,once=True,target=object())
            push.assert_not_called()
    def test_repeat_stops_after_failure(self):
        event=mock.Mock();event.is_set.return_value=False;event.wait.return_value=False
        with mock.patch.object(main,"commit_and_push",return_value="failed") as push:
            main.auto_push_loop("repo",60,event,once=False,target=object())
            push.assert_called_once()
    def test_invalid_wait_is_rejected(self):
        for n in (0,-1,10081):
            with self.assertRaises(ValueError): main.auto_push_loop("repo",n)
    def test_repeat_waits_each_time(self):
        event=mock.Mock();event.is_set.return_value=False;event.wait.side_effect=[False,False,True]
        with mock.patch.object(main,"commit_and_push",return_value="success") as push:
            main.auto_push_loop("repo",60,event,once=False,target=object())
            self.assertEqual(push.call_count,2)
            self.assertEqual(event.wait.call_count,3)

if __name__=="__main__": unittest.main()
