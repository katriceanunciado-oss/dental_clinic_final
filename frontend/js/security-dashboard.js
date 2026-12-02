function table(rows,cols){const t=document.createElement('table'),head=t.createTHead().insertRow();cols.forEach(c=>{const th=document.createElement('th');th.textContent=c;head.appendChild(th)});const b=t.createTBody();rows.forEach(r=>{const tr=b.insertRow();cols.forEach(c=>{tr.insertCell().textContent=r[c]??''})});return t}
async function refresh(){const r=await fetch('/api/security/dashboard');if(!r.ok){location.href='index.html';return}const d=await r.json();const metrics=document.getElementById('metrics');metrics.replaceChildren();const values={'Successful Logins':d.counts.LOGIN_SUCCESS||0,'Failed Logins':d.counts.LOGIN_FAILED||0,'Accounts Locked':d.locked_now,'Blocked IPs':d.blocked_ips,'OTPs Sent':d.counts.OTP_SENT||0,'OTP Failures':d.counts.OTP_FAILED||0,'Alert Emails':d.counts.ALERT_EMAIL_SENT||0};Object.entries(values).forEach(([name,value])=>{const card=document.createElement('div');card.className='security-card';card.textContent=name;const strong=document.createElement('strong');strong.textContent=value;card.appendChild(strong);metrics.appendChild(card)});for(const [id,rows,cols] of [['hours',d.hours,['hour','failures']],['ips',d.top_ips,['ip_address','failures']],['flags',d.flags,['pattern','target','severity','details','created_at']]])document.getElementById(id).replaceChildren(table(rows,cols));
 window.securityEvents=d.events||[];
 const select=document.getElementById('event-filter'),old=select.value;
 const types=[...new Set(window.securityEvents.map(e=>e.event_type))].sort();
 select.replaceChildren(new Option('All events',''),...types.map(x=>new Option(x,x)));select.value=old;
 renderEvents();renderHours(d.hours||[]);
}
function renderEvents(){
 const type=document.getElementById('event-filter').value,ip=document.getElementById('ip-filter').value.trim().toLowerCase(),date=document.getElementById('date-filter').value;
 const rows=(window.securityEvents||[]).filter(e=>(!type||e.event_type===type)&&(!ip||String(e.ip_address||'').toLowerCase().includes(ip))&&(!date||String(e.created_at||'').slice(0,10)===date));
 document.getElementById('events').replaceChildren(table(rows,['event_type','username_typed','ip_address','details','created_at']));
}
function renderHours(hours){
 const chart=document.getElementById('hours-chart');chart.replaceChildren();const max=Math.max(1,...hours.map(x=>Number(x.failures)||0));
 hours.sort((a,b)=>Number(a.hour)-Number(b.hour)).forEach(x=>{const bar=document.createElement('div');bar.className='hour-bar';const rect=document.createElement('div');rect.style.height=Math.max(2,120*Number(x.failures)/max)+'px';rect.title=x.failures+' failed logins';const caption=document.createElement('span');caption.textContent=x.hour+':00';bar.append(rect,caption);chart.append(bar)});
}
for(const id of ['event-filter','ip-filter','date-filter'])document.getElementById(id).addEventListener('input',renderEvents);
document.getElementById('clear-filters').onclick=()=>{for(const id of ['event-filter','ip-filter','date-filter'])document.getElementById(id).value='';renderEvents()};
refresh();setInterval(refresh,60000);