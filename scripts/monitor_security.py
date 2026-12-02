"""Run from project root: python scripts/monitor_security.py"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.models import Database
from backend.security import now, IP_THRESHOLD
from datetime import timedelta

def main():
    db=Database();current=now();since=current-timedelta(hours=24)
    events=db.fetch_all('SELECT event_type,username_typed,user_id,ip_address,created_at FROM security_events WHERE created_at >= %s',(since,))
    findings=[]
    fails=[e for e in events if e['event_type']=='LOGIN_FAILED']
    ips={}
    for e in fails:ips[e['ip_address']]=ips.get(e['ip_address'],0)+1
    for ip,count in ips.items():
        if count>=IP_THRESHOLD:findings.append(('IP_OVER_THRESHOLD',ip,'HIGH',f'{count} failed logins'))
    users={}
    for e in fails:users.setdefault(e['username_typed'],set()).add(e['ip_address'])
    for username,unique_ips in users.items():
        if username and len(unique_ips)>=3:findings.append(('ACCOUNT_TARGETED',username,'MED',f'{len(unique_ips)} source IPs'))
    otp=[e for e in events if e['event_type']=='OTP_FAILED']
    for uid in {e['user_id'] for e in otp if e['user_id'] is not None}:
        times=sorted(e['created_at'] for e in otp if e['user_id']==uid)
        if any(sum(t<=u<=t+timedelta(minutes=10) for u in times)>=5 for t in times):
            findings.append(('OTP_GUESSING',str(uid),'MED','5+ failures in 10 minutes'))
    for e in events:
        if e['event_type']=='LOGIN_SUCCESS' and 0<=e['created_at'].hour<5:
            findings.append(('OFF_HOURS_LOGIN',str(e['user_id']),'INFO',str(e['created_at'])))
    created=0
    for pattern,target,severity,details in set(findings):
        db.execute('INSERT IGNORE INTO security_flags(pattern,target,severity,details,flag_date,created_at) VALUES(%s,%s,%s,%s,%s,%s)',(pattern,target,severity,details,current.date(),current))
        created+=db.cursor.rowcount
    print('Dental Clinic Security Monitoring -',current,'PHT')
    print('Events scanned:',len(events),'Flags found:',len(findings),'New flags:',created)
    for pattern,target,severity,details in findings:print(f'[{severity}] {pattern}: {target} - {details}')

if __name__=='__main__':main()
