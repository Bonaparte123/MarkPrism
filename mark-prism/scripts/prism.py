"""MarkPrism 本地提取、变更分析与离线打包。仅需 Python 3.10+。"""
import argparse, base64, hashlib, html, json, re, sys
from pathlib import Path
from urllib.parse import unquote
import layout

ASSETS = Path(__file__).resolve().parents[1] / "assets"
LINK = re.compile(r'(!?)\[\[([^\]\n]+)\]\]|!\[([^\]]*)\]\(([^)]+)\)')
def digest(s):
    return hashlib.sha256(s.encode() if isinstance(s,str) else s).hexdigest()

def read(p):
    return p.read_text(encoding="utf-8-sig")

def dump(x):
    return json.dumps(x, ensure_ascii=False, indent=2)

def clean(s):
    if s.startswith("---\n"):
        m = re.search(r"^---\s*$", s[4:], re.M)
        if not m: raise ValueError("笔记属性没有闭合")
        s = s[4+m.end():]
    if s.count("%%")%2 or s.count("<!--")!=s.count("-->"):
        raise ValueError("注释未闭合，停止发布")
    return re.sub(r'%%.*?%%|<!--.*?-->', '', s, flags=re.S).strip()

def fragment(s, part):
    if not part: return s
    if part.startswith("^"):
        hits=[b for b in re.split(r'\n\s*\n|\n(?=#{1,6} )',s) if b.rstrip().endswith(part)]
        if len(hits)==1: return hits[0].rstrip()[:-len(part)].strip()
    else:
        hits=list(re.finditer(r'^(#{1,6})[ \t]+'+re.escape(part)+r'[ \t]*$',s,re.M))
        if len(hits)==1:
            rest=s[hits[0].end():]
            return re.split(r'^#{1,'+str(len(hits[0][1]))+r'}\s',rest,1,flags=re.M)[0].strip()
    raise ValueError("嵌入范围缺失或重名："+part)

def parse(src, root, allow):
    if not src.is_relative_to(root): raise ValueError("笔记不在指定范围内")
    raw=read(src)
    s=clean(raw)
    direct,files,warnings,images=[],{},[],{}
    def nested(m):
        return (m[2] or m[3] or '').split('|')[-1] if not (m[1] or m[4]) else ''
    def resolve(m):
        item,_,alias=(m[2] or m[4]).partition('|')
        ref,_,part=unquote(item).partition('#')
        label=alias or m[3] or Path(ref).stem
        embed=bool(m[1] or m[4])
        if not ref: return label
        if any(c in ref for c in ':*?"<>') or Path(ref).is_absolute() or '..' in Path(ref).parts:
            warnings.append("未读取外部或越界引用 "+ref)
            return label if not embed else ''
        name=ref if Path(ref).suffix else ref+'.md'
        paths={p.resolve() for p in [src.parent/name,root/name] if p.resolve().is_relative_to(root) and p.is_file()}
        if len(paths)!=1:
            warnings.append("引用不存在或重名，需提供明确相对路径 "+ref)
            return label if not embed else ''
        p=paths.pop()
        key=p.relative_to(root).as_posix()
        ext=p.suffix.lower()
        if ext=='.md':
            body=fragment(clean(read(p)),part)
            files[key+'#'+part]=digest(body)
            body=LINK.sub(nested,body)
            direct.append(dict(path=key,part=part,embed=embed,context=body))
            return body if embed else label
        data=p.read_bytes()
        files[key]=digest(data)
        direct.append(dict(path=key,embed=embed))
        if not embed: return label
        if ext not in ['.jpg','.jpeg','.png','.webp','.gif'] or key not in allow:
            warnings.append("附件需审核并明确允许或转换为静态图片 "+key)
            return ''
        tag='mp-img-'+digest(data)[:16]
        images[tag]='data:image/'+ext[1:].replace('jpg','jpeg')+';base64,'+base64.b64encode(data).decode()
        return '\n\n{{'+tag+'}}\n\n'
    s=LINK.sub(resolve,s)
    title=re.search(r'^# +(.+)$',s,re.M)
    parts=re.split(r'^## +(.+)$',s,flags=re.M)
    pre=re.sub(r'^# .+$','',parts[0],flags=re.M).strip()
    if pre or len(parts)==1: parts=['','概述',pre]+parts[1:]
    sections={}
    for k,body in zip(parts[1::2],parts[2::2]):
        k=k.strip()
        if k in sections: raise ValueError("二级标题重名 "+k)
        sections[k]=body.strip()
        if not body.strip() or re.search(r'^#{3,6} .+\n(?:\s*\n)*(?=#|\Z)',body+'\n',re.M):
            warnings.append("空标题，请确认展开意图 "+k)
    return dict(title=title[1].strip() if title else src.stem,sections=sections,
                direct=direct,files=files,warnings=warnings,source=digest(raw)),images

def layout_review(chapters):
    """只提示人工校阅，不替用户删稿。宽度以近似汉字格计算。"""
    from unicodedata import east_asian_width
    def width(s):
        return sum(1 if east_asian_width(ch) in 'WF' else .55 for ch in s)
    notes=[]
    questions=[]
    for chapter in chapters:
        for slide in chapter['slides']:
            title,body=slide[:2]
            columns=16 if len(slide)>2 and slide[2] else 36
            lines=sum(max(1, int((width(row)+columns-.01)//columns)) for row in body.splitlines())
            if lines>6 or width(title)>(19 if columns==16 else 32):
                notes.append(f'「{title}」建议检查投影换行与密度，正文约 {lines} 行')
            if title.rstrip().endswith(('？','?')):
                questions.append(title)
                if len(questions)==3:
                    notes.append(f'从「{questions[0]}」开始连续提问，检查每次翻页是否给出新证据')
            else:
                questions.clear()
    return notes

def run(a):
    src=Path(a.note).resolve()
    project=Path(a.project).resolve()
    root=Path(a.root).resolve() if a.root else src.parent
    config=project/'project.json'
    state=project/'state.json'
    spec=json.loads(read(config)) if config.exists() else {}
    info,images=parse(src,root,spec.get("images",[]))
    old=json.loads(read(state)) if state.exists() else {}
    sections=info['sections']
    design=spec.get('chapters',{})
    saved=project/'layout.json'
    option=Path(a.layout).resolve() if a.layout else saved
    if a.layout and not option.is_file():raise ValueError('版式文件不存在')
    chosen=layout.read_json(option) if option.exists() else dict(title=info['title'],direction='original')
    if a.action!='inspect':
        chosen=layout.validate(chosen,info['title'],sections)
    elif not isinstance(chosen,dict):
        raise ValueError('版式文件格式异常')
    stamps={k:digest(dump([v,design.get(k)])) for k,v in sections.items()}
    changed=[k for k in dict.fromkeys([*stamps,*old.get('sections',{})]) if stamps.get(k)!=old.get('sections',{}).get(k)]
    impacted=set(changed)
    while True:
        more={k for k,v in design.items() if impacted.intersection(v.get("depends",[]))}
        if more<=impacted: break
        impacted.update(more)
    current=dict(source=info['source'],sections=stamps,files=info['files'],design=digest(dump(spec)))
    if option.exists():
        current['layout']=digest(dump(chosen))
    for key in ['module.js','style.css']:
        f=project/key
        if f.exists(): current[key]=digest(f.read_bytes())
    changes=dict(changed=changed,review=sorted(impacted),other=[k for k in current.keys() | old.keys() if k!='sections' and old.get(k)!=current.get(k)])
    if a.action=='inspect':
        print(dump(dict(**info,changes=changes,layout=chosen)))
        return
    if not a.reviewed: raise ValueError("须先审核授权范围、章节意图、事实、附件和项目代码，再用 --reviewed 打包")
    if info['warnings']: raise ValueError('；'.join(info['warnings']))
    if spec.get('conflicts'): raise ValueError("存在未决核心观点冲突，请先与用户讨论")
    pending=spec.get('pending',{})
    unknown=(set(pending)|set(design))-set(sections)
    if unknown: raise ValueError("项目章节需同步 "+str(unknown))
    chapters=[]
    for k,body in sections.items():
        d=design.get(k,{})
        lines=[x.strip() for x in re.split(r'\n\s*\n',body) if x.strip()]
        content=[]
        for x in d.get('body',['@source']):
            content.extend(lines if x=='@source' else [x])
        brief=next((t for t in lines if not t.startswith('{{')),'请看图示')
        slides=d.get('slides',[[k,brief[:100]+('…' if len(brief)>100 else '')]])
        chapters.append(dict(title=k,body=content,slides=slides,page=d.get('page',False),pending=pending.get(k,'')))
    public={k:spec[k] for k in ['subject','lead','refs','config','art','theme'] if k in spec}
    for key,(section,label,lo,hi) in spec.get('bindings',{}).items():
        hits=re.findall(re.escape(label)+r'[：:]\s*([0-9]+)(?=\s|，|。|、|$)', sections.get(section,''))
        if len(hits)!=1 or not lo<=int(hits[0])<=hi:
            raise ValueError("标准参数缺失、重复或超出范围 "+label)
        public.setdefault('config',{})[key]=int(hits[0])
    public.update(title=info['title'],chapters=chapters,images=images,layout=chosen)
    data=dump(public).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    css=read(ASSETS/'base.css')+('\n'+read(project/'style.css') if 'style.css' in current else '')+'\n'+read(ASSETS/'layout.css')
    module=read(project/'module.js') if 'module.js' in current else ''
    js=read(ASSETS/'viewer.js')
    if re.search('</(?:script|style)',module+css,re.I): raise ValueError("模块中含结束标签")
    template=read(ASSETS/'page.html')
    fields=dict(CSS=css,DATA=data,MODULE=module,JS=js,TITLE=html.escape(info['title']))
    page=re.sub(r'@@(\w+)@@',lambda m:fields[m[1]],template)
    trial=a.action=='preview'
    out=Path(a.out).resolve() if a.out else project/('preview.html' if trial else 'report.html')
    if out.suffix.lower()!='.html' or out==src: raise ValueError("输出需为独立 HTML")
    if pending and not trial: out=out.with_name(out.stem+'-待审核.html')
    if trial:
        if out.exists() and 'name="layout-studio"' not in read(out)[:512]:
            raise ValueError('预览不能覆盖现有成品，请换用独立路径')
        meta=layout.choices(project,chosen,public)
        out.parent.mkdir(parents=True,exist_ok=True)
        out.write_text(layout.preview(ASSETS,page,meta,dump),encoding='utf8')
        print(dump(dict(preview=str(out),options=[o['name'] for o in meta['options']],dense=chapters[meta['dense']]['title'],review=pending)))
        return
    out.parent.mkdir(parents=True,exist_ok=True)
    project.mkdir(parents=True,exist_ok=True)
    out.write_text(page,encoding="utf8")
    if a.layout:
        saved.write_text(dump(chosen),encoding='utf8')
    state.write_text(dump(current),encoding="utf8")
    print(dump(dict(output=str(out),changes=changes,review=pending,layout_review=layout_review(chapters))))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=['inspect','preview','build'])
    parser.add_argument('note')
    parser.add_argument('project')
    parser.add_argument('--root')
    parser.add_argument('--out')
    parser.add_argument('--layout',help='来自试排的 JSON 文件。build 成功后写入项目的 layout.json')
    parser.add_argument('--reviewed',action='store_true')
    try: run(parser.parse_args())
    except (ValueError,OSError) as e: parser.error(str(e))
