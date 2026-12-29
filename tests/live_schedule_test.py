"""Real 60-second elapsed-time test against isolated local Git remote, no GitHub writes."""
import sys, time, threading
from pathlib import Path
from unittest import mock
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_autopush import Integration
import main, safe_push
case=Integration()
case.setUp()
try:
    head=case.remote_head()
    case.write("src/main.py","x=12\n")
    results=[]
    target=case.target
    def bridge(folder,target,stop_event):
        outcome=safe_push.execute(target,stop_event=stop_event,allow_local=True)
        results.append((time.monotonic()-start,outcome[0]))
        return outcome[0]
    event=threading.Event()
    with mock.patch.object(main,"commit_and_push",side_effect=bridge):
        start=time.monotonic()
        worker=threading.Thread(target=main.auto_push_loop,args=(str(case.repo),1,event),kwargs={"once":True,"target":target})
        worker.start()
        time.sleep(2)
        assert case.remote_head()==head, "unexpected early push"
        assert not results
        worker.join(75)
        assert not worker.is_alive()
        assert len(results)==1
        elapsed,result=results[0]
        assert elapsed>=59.8 and result=="success",results
        assert case.remote_head()!=head
        assert case.remote_head()==case.git("rev-parse","HEAD")
        print(f"PASS: real 1-minute schedule waited {elapsed:.2f}s, exactly one commit and push to isolated remote.")
finally:
    case.tearDown()
