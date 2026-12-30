# gắn 1 file video đã có vào job, xuất + lưu Drive (chưa đăng app), tạo ảnh soi tay
import sys,os,shutil
sys.path.insert(0,os.getcwd()); sys.stdout.reconfigure(encoding='utf-8')
import lam_tiep as lt
from core import auto
from core.jobs import load_job,save_job,set_step,job_path
auto.post_to_app=lambda *_:"⏸️ Chưa đăng app: chờ soi bàn tay."
import glob
pid,src=sys.argv[1:3]; d=os.path.basename(sorted(glob.glob(f"jobs/*_{pid}"))[-1]); j=load_job(d)
dst=job_path(j)/"clips"/("local_api_lay_lai_"+os.path.basename(src)); dst.parent.mkdir(exist_ok=True); shutil.copy2(src,dst)
set_step(load_job(d),"tao_clip","xong",provider="local_video_api",clip=[str(dst)],cach=auto.TREO)
for l,_ in auto._finish(d,load_job(d)): print(l[:160],flush=True)
j=load_job(d); j.pop("cho_lam",None); save_job(j); print("SOI TAY:",lt.hand_sheet(j))
