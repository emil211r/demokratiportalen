#!/usr/bin/env python3
"""Automatisk research-input fra Demokratiportalen; ingen browser eller HAR-fil.

Installér: python -m pip install websocket-client
Kør:       python demokratiportalen_agent.py
Output:    demokratiportalen_agent_data.json

Eksperimentel Streamlit-klient. Antag ikke at resultater er fuldstændige:
læs altid status og fejl i output. AI-resuméer skal kontrolleres i originalen.
"""
import argparse
import csv
import json
import re
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urljoin, urlparse
from zoneinfo import ZoneInfo

try:
    import websocket
except ImportError:
    raise SystemExit('Mangler websocket-client. Installér: python -m pip install websocket-client')

BASE='https://demokratiportalen.gravercentret.dk/'
WSS='wss://demokratiportalen.gravercentret.dk/_stcore/stream'
KOMMUNER=['Læsø','Brønderslev','Frederikshavn','Hjørring','Jammerbugt','Mariagerfjord','Morsø','Rebild','Thisted','Vesthimmerlands','Aalborg']
ORD='"Referat" OR "Dagsorden"'

def enc(n):
    out=bytearray()
    while n>127: out.append((n&127)|128); n >>= 7
    out.append(n); return bytes(out)
def prop(n,data): return enc((n<<3)|2)+enc(len(data))+data
def integer(b,i):
    n=0;shift=0
    while True:
        v=b[i];i+=1;n|=(v&127)<<shift
        if v<128:return n,i
        shift+=7
        if shift>63:raise ValueError('Ugyldig protobuf-længde')
def fields(b):
    pos=0;out=[]
    while pos<len(b):
        key,pos=integer(b,pos); kind=key&7; number=key>>3
        if not number:raise ValueError('Ugyldigt felt')
        if kind==2:
            length,pos=integer(b,pos);end=pos+length
            if end>len(b):raise ValueError('For kort besked')
            out.append((number,b[pos:end]));pos=end
        elif kind==0: _,pos=integer(b,pos)
        elif kind==1:pos+=8
        elif kind==5:pos+=4
        else:raise ValueError('Ukendt wiretype')
    return out
def field(b,n): return next((v for k,v in fields(b) if k==n),None)

def start(query):
    # Streamlit BackMsg.rerun_script / ClientState: query, sidens navn og klientoplysninger.
    context=prop(1,b'Europe/Paris')+b'\x10'+enc((1<<64)-60)+prop(3,b'da-DK')+prop(4,(BASE+'Databasen').encode())+b'\x28\x00'+prop(6,b'light')
    state=prop(1,query.encode())+prop(2,b'')+prop(3,b'')+prop(4,b'Databasen')+prop(8,context)
    return prop(11,state)

class Table(HTMLParser):
    def __init__(self):super().__init__();self.body=False;self.row=None;self.cell=None;self.href='';self.rows=[]
    def handle_starttag(self,tag,attrs):
        d=dict(attrs)
        if tag=='tbody':self.body=True
        if self.body and tag=='tr':self.row=[];self.href=''
        if self.body and tag=='td':self.cell=[]
        if self.body and tag=='a' and d.get('href'):self.href=urljoin(BASE,d['href'])
    def handle_data(self,data):
        if self.cell is not None:self.cell.append(data)
    def handle_endtag(self,tag):
        if tag=='td' and self.cell is not None:self.row.append(' '.join(''.join(self.cell).split()));self.cell=None
        if tag=='tr' and self.row is not None:
            if self.row:self.rows.append([self.href]+self.row[1:])
            self.row=None
        if tag=='tbody':self.body=False

def event(b):
    delta=field(b,5)
    if not delta:return None
    block=field(delta,6)
    if block:
        exp=field(block,4)
        if exp:
            title=field(exp,1)
            if title:return ('punkt',title.decode('utf8'))
    element=field(delta,3)
    if element:
        md=field(element,29)
        if md:
            body=field(md,1)
            if body:return ('tekst',body.decode('utf8'))
    return None

def wsread(query,mode):
    ws=websocket.create_connection(WSS,subprotocols=['streamlit'],origin=BASE.rstrip('/'),timeout=5)
    frames=[]; table=None; completed=False; deadline=time.monotonic()+65
    try:
        ws.send_binary(start(query))
        while time.monotonic()<deadline:
            try:msg=ws.recv()
            except websocket.WebSocketTimeoutException:continue
            if not msg:break
            if isinstance(msg,str):msg=msg.encode()
            frames.append(msg)
            if mode=='search':
                txt=msg.decode('utf8','ignore')
                if '<tbody' in txt:
                    p=Table();p.feed(txt);table=p.rows
            # Streamlit ForwardMsg.script_finished = 0 (SCRIPT_FINISHED_SUCCESSFULLY).
            if msg==b'\x30\x00':completed=True;break
    finally:ws.close()
    return frames,table,completed

def search(day,municipalities):
    query=urlencode({'region':'Region Nordjylland','kommune':','.join(x+' Kommune' for x in municipalities),'udvalg':'None','dato':f'{day},{day}','q':ORD})
    frames,table,complete=wsread(query,'search')
    if table is None:raise RuntimeError('Ingen resultattabel modtaget; kan være en tom dag eller en fejl')
    if not complete:raise RuntimeError('Søgningen blev ikke bekræftet færdig')
    return table

def normalized(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def details(url):
    frames,_,complete=wsread(urlparse(url).query,'details')
    points=[];current=None;links=[];warnings=0
    for b in frames:
        try:ev=event(b)
        except (ValueError,IndexError,UnicodeDecodeError):warnings+=1;continue
        if not ev:continue
        kind,text=ev
        if kind=='punkt':current={'titel':text.lstrip('🟡 ').strip(),'resumer':[]};points.append(current)
        elif 'gå til originalt link' in text.lower():links.extend(re.findall(r'https?://[^\s)]+',text))
        elif current and (text.startswith('**Opsummering:**') or 'ingen tekst at lave et resumé' in text.lower()):current['resumer'].append(text)
    for p in points:
        vals=list(dict.fromkeys(p['resumer']))
        p['resumer']=[x for x in vals if not any(len(y)>len(x) and y.startswith(x) for y in vals)]
    return {'punkter':points,'originale_links':list(dict.fromkeys(links)),'faerdig':complete,'ukendte_beskeder':warnings}

def main():
    ap=argparse.ArgumentParser(description='Hent kommunale punkter og AI-resuméer til en journalistisk agent.')
    ap.add_argument('--output',default='demokratiportalen_agent_data.json');ap.add_argument('--workers',type=int,default=3,choices=[1,2,3]);args=ap.parse_args()
    today=datetime.now(ZoneInfo('Europe/Copenhagen')).date();first=today-timedelta(days=7);last=today+timedelta(days=10)
    print(f'Søger fra {first} til {last}.',flush=True)
    found={};problems=[];searchlog=[]
    for offset in range(18):
        day=first+timedelta(days=offset); print('Søger',day,flush=True)
        try:
            rows=search(day,KOMMUNER);searchlog.append({'dato':str(day),'antal':len(rows)})
            if len(rows)>=100:
                rows=[]
                for name in KOMMUNER:
                    try:
                        part=search(day,[name]);rows.extend(part)
                        if len(part)>=100:problems.append({'dato':str(day),'kommune':name,'problem':'Mulig afkortning ved 100 resultater'})
                    except Exception as e:problems.append({'dato':str(day),'kommune':name,'problem':str(e)})
            for row in rows:
                if row and row[0]:found[row[0]]=row
        except Exception as e:problems.append({'dato':str(day),'problem':str(e)})
        time.sleep(0.2)
    columns=['link','dato','titel','kommune','moede','udvalg'];items=[dict(zip(columns,row)) for row in found.values()]
    meetings={}
    for item in items:
        m=parse_qs(urlparse(item['link']).query).get('moede_id',[item['link']])[0]
        meetings.setdefault(m,[]).append(item)
    print(f'Henter overblik for {len(meetings)} møder og {len(items)} punkter.',flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs={pool.submit(details,rs[0]['link']):rs for rs in meetings.values()}
        for done in as_completed(jobs):
            group=jobs[done]
            try:
                d=done.result()
                for item in group:
                    matches=[p for p in d['punkter'] if normalized(p['titel'])==normalized(item.get('titel',''))]
                    item['originale_links']=d['originale_links'];item['faerdig']=d['faerdig']
                    if len(matches)==1 and matches[0]['resumer']:
                        item['status']='matchet_kontroller';item['ai_resumer']=matches[0]['resumer']
                    else:item['status']='uklar_eller_manglende_kobling';item['ai_resumer']=[]
                    if not d['faerdig']:problems.append({'link':item['link'],'problem':'Detaljesiden blev ikke bekræftet færdig'})
            except Exception as e:
                for item in group:item.update(status='fejl',ai_resumer=[],fejl=str(e))
                problems.append({'moede':group[0].get('moede'),'problem':str(e)})
            print('Møde færdigt:',group[0].get('moede',''),flush=True)
    out={'periode':{'start':str(first),'slut':str(last),'timezone':'Europe/Copenhagen'},'soegeord':ORD,'antal_punkter':len(items),'antal_moeder':len(meetings),'soegelog':searchlog,'problemer':problems,'punkter':items,'forbehold':'AI-resuméer er sekundære kilder. Kontrollér fakta og beslutningsstatus i kommunens original. Søgningens dækning og datoafgrænsning er ikke dokumenteret. Fejl og mulige grænser står i problemer.'}
    with open(args.output,'w',encoding='utf8') as f:json.dump(out,f,ensure_ascii=False,indent=2)
    print('Gemt',args.output,';',len(problems),'problemer. Kontrollér altid loggen.',flush=True)
if __name__=='__main__':main()
