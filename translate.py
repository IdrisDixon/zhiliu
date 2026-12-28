"""Cached, offline OPUS-MT English to Chinese translation. No API tokens."""
import hashlib
import io
import os
from pathlib import Path
import re
import sqlite3
import threading
import urllib.request
import zipfile

ROOT=Path(__file__).resolve().parent
MODEL=ROOT/'.models'/'translate-en_zh-1_9'
URL='https://argos-net.com/v1/translate-en_zh-1_9.argosmodel'
SHA='433e7c4f034d87fbe2353161e05f18646d7999452f801a4e1f0378522b9850ab'
MIRRORS=(
    'https://huggingface.co/shethjenil/argostranslate/resolve/dbf229d6675e9ea11aeeb364a8d55fc81418d531/translate-en_zh.argosmodel',
    'https://huggingface.co/TiberiuCristianLeon/Argostranslate/resolve/0fbbd0e16e6b24c56685217b8a0b3bbffc9775c7/en_zh.argosmodel',
)
LOCK=threading.Lock()
_ENGINE=None
_VERSION='opus-zh-1.9.5'


def prepare():
    required=['sentencepiece.model','model/config.json','model/model.bin','model/shared_vocabulary.json']
    if all((MODEL/k).is_file() for k in required):
        return
    print('首次使用，正在获取英译中语言包…',flush=True)
    for url in (URL,*MIRRORS):
        try:
            with urllib.request.urlopen(url,timeout=65) as response:
                data=response.read(84_000_000)
            if hashlib.sha256(data).hexdigest()==SHA:
                break
            print('跳过校验值不匹配的语言包',flush=True)
        except OSError as exc:
            print('翻译源暂不可用',type(exc).__name__,getattr(exc,'code',''),flush=True)
    else:
        raise RuntimeError('语言包不可用')
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for file in required+['README.md','metadata.json']:
            dst=MODEL/file
            dst.parent.mkdir(parents=True,exist_ok=True)
            content=z.read(MODEL.name+'/'+file)
            dst.with_suffix('.part').write_bytes(content)
            dst.with_suffix('.part').replace(dst)


def engine():
    global _ENGINE
    if os.environ.get('ZHILIU_NO_MODEL')=='1':
        raise RuntimeError('语言包不可用')
    if _ENGINE is None:
        import ctranslate2 as ct
        import sentencepiece as sp
        prepare()
        tokenizer=sp.SentencePieceProcessor(model_file=str(MODEL/'sentencepiece.model'))
        precision='int8' if 'int8' in ct.get_supported_compute_types('cpu') else 'float32'
        translator=ct.Translator(str(MODEL/'model'),device='cpu',compute_type=precision,inter_threads=1,intra_threads=3)
        _ENGINE=tokenizer,translator
    return _ENGINE


def normalize(line):
    line=line.replace('▁',' ').replace('⁇',' ').strip()
    line=re.sub(r'(?<=[\u4e00-\u9fff])\?', '？',line)
    line=re.sub(r'(?<=[\u4e00-\u9fff]):\s*','：',line)
    line=re.sub(r"(?<=[\u4e00-\u9fff])['\u2019]\.$",'”。',line)
    line=re.sub(r'["\u201c\u2018]([^"\u201d\u2019]+)["\u201d\u2019]',r'“\1”',line)
    line=re.sub(r"‘([^’']+)[’']",r'“\1”',line)
    line=line.replace('”.','”。').replace('”,','”，').replace('？.','？').replace('。.','。')
    line=line.replace('精密打击','精准打击').replace('乌斯泰德领导人','被罢免的领导人')
    line=re.sub(r'(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])','',line.strip())
    line=re.sub(r'\s*([，。；！？、：])\s*',r'\1',line)
    line=re.sub(r'(?<=[\u4e00-\u9fff]),\s*','，',line)
    line=re.sub(r'(?<=[\u4e00-\u9fff])\.$','。',line)
    for old,new in [('特朗普普','特朗普'),('唐纳德·川普','唐纳德·特朗普'),('美国。S。','美国'),('尼维迪亚','英伟达'),('Nvidia','英伟达')]:
        line=line.replace(old,new)
    return line


def prepare_sentence(s):
    # Disambiguate news headline vocabulary before translation.
    s=s.replace('‘','"').replace('’',"'")
    s=re.sub(r"\bNor'easter\b",'northeastern US storm',s)
    s=s.replace('explode in strength','rapidly intensify')
    s=re.sub(r'\bcharges (?!a fee|fees|\$)([^,;:]{2,60}?) over (?!(?:\$|£|€|\d))',
             r'accuses \1 in a case involving ',s)
    s=re.sub(r'\b(?:stampede|crowd crush)\b','crowd accident',s,flags=re.I)
    s=re.sub(r'\b(concert|stadium) crush\b',r'\1 crowd accident',s,flags=re.I)
    s=s.replace('killed in crowd accident','killed in a crowd accident')
    # Preserve brand terms that would otherwise be translated as common nouns.
    names={}
    for name in ('Megaspeed','Anthropic','Game Boy','TechCrunch'):
        if name in s and 'XYZ' not in s:
            s=s.replace(name,'XYZ')
            names['XYZ']=name
    return s,names


def translation_score(original,zh):
    score=0
    if not zh or zh.endswith(('，',',','：',':','、')):score-=6
    if not re.search('[\u4e00-\u9fff]',zh):score-=2
    if 'XYZ' in original and 'XYZ' not in zh:score-=6
    # Prefer hypotheses retaining dates and figures over clipped alternatives.
    for n in set(re.findall(r'\b\d{2,}\b',original)):
        if n not in zh.replace(' ','').replace(',',''):score-=2
    return score


def generate(lines):
    tokenizer,model=engine()
    prefix={'Show HN: ':'作品展示：','Ask HN: ':'社区提问：','Live: ':'实时报道：'}
    tags=[next((p for p in prefix if s.startswith(p)),'') for s in lines]
    prepared=[prepare_sentence(s[len(tag):]) for s,tag in zip(lines,tags)]
    tokens=[tokenizer.encode(s,out_type=str) for s,_ in prepared]
    outputs=model.translate_batch(tokens,max_batch_size=16,beam_size=3,num_hypotheses=3,
                                  max_decoding_length=150,repetition_penalty=1.04,no_repeat_ngram_size=5)
    result=[]
    for (source,names),tag,t in zip(prepared,tags,outputs):
        options=[normalize(''.join(h)) for h in t.hypotheses]
        translated=max(options,key=lambda h:translation_score(source,h))
        for key,name in names.items():
            translated=translated.replace(key,name)
        if 'crowd accident' in source:
            translated=re.sub('人群事故|人群意外|群众事故|人员拥挤事故','踩踏事故',translated)
        if 'Premier League' in source:
            translated=translated.replace('总理联赛','英超联赛').replace('总理联盟','英超联赛')
        result.append(prefix.get(tag,'')+translated.rstrip('，,'))
    return result


def translate_stories(rows,folder):
    fields=[(a,k,a[k]) for a in rows for k in ('title','summary')
            if a.get(k) and not (k=='title' and a['source']=='ph')]
    lines=list(dict.fromkeys(val for _,_,val in fields))
    keys={s:hashlib.sha256((_VERSION+s).encode()).hexdigest() for s in lines}
    with LOCK:
        conn=sqlite3.connect(Path(folder)/'translations.sqlite3')
        try:
            conn.execute('CREATE TABLE IF NOT EXISTS translated (key TEXT PRIMARY KEY,value TEXT,ts INTEGER DEFAULT (unixepoch()))')
            cached={}
            for line in lines:
                row=conn.execute('SELECT value FROM translated WHERE key=?',(keys[line],)).fetchone()
                if row:
                    cached[line]=row[0]
            missing=[s for s in lines if s not in cached]
            if missing:
                values=generate(missing)
                cached.update(zip(missing,values))
                conn.executemany('INSERT OR REPLACE INTO translated(key,value) VALUES(?,?)',[(keys[s],cached[s]) for s in missing])
                conn.execute("DELETE FROM translated WHERE ts < unixepoch()-86400*45")
                conn.commit()
        finally:
            conn.close()
    for a,k,original in fields:
        a['original' if k=='title' else 'originalText']=original
        a[k]=cached[original].strip() or original
        if k=='title':a[k]=a[k].removesuffix('。')
    for a in rows:
        if not re.search('[\u4e00-\u9fff]',a.get('summary','')) and a.get('original'):
            # Headline-only feeds such as Hacker News may provide no article excerpt.
            a['summary']=a['title']
            a['title']=a['original']
            a['headlineOnly']='1'
        if a['source']=='ph' and a.get('originalText'):
            a['original']=a['title']


if __name__=='__main__':
    engine()
    print('英译中已就绪')
