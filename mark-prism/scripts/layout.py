"""只让公开、经过校验的版式选择进入成品。"""
import json

DIRECTIONS = ('original','folio','plate')
READING = ('native','flow','margin','figure')
STAGE = ('native','reverse','center')

def validate(choice, title, names):
    if not isinstance(choice,dict) or set(choice)-{'title','direction','chapters'}:
        raise ValueError('版式文件只接受 title、direction、chapters')
    if choice.get('title')!=title:
        raise ValueError('版式与当前作品标题不符，请核对作品或迁移标题')
    if choice.get('direction') not in DIRECTIONS:
        raise ValueError('未知整体版式')
    chapters=choice.get('chapters',{})
    if not isinstance(chapters,dict): raise ValueError('章节设置需按标题保存')
    for key, opts in chapters.items():
        if key not in names: raise ValueError('需迁移或移除原章节的排版选择：'+key)
        if not isinstance(opts,dict) or set(opts)-{'reading','stage'}:
            raise ValueError('章节设置只接受 reading、stage')
        if opts.get('reading','native') not in READING or opts.get('stage','native') not in STAGE:
            raise ValueError('不支持的章节版式：'+key)
    return dict(title=title,direction=choice['direction'],chapters=chapters)

def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def choices(project, selected, public):
    title=public['title']
    chapters=public['chapters']
    names=[c['title'] for c in chapters]
    path=project/'directions.json'
    if path.exists():
        options=read_json(path)
    else:
        options=[
            dict(name='原稿',description='保留已有构图与章节节奏。',direction='original'),
            dict(name='旁题精读',description='小标题放在页边，沿正文阅读长论证。',direction='folio'),
        ]
        if public.get('art') or any('{{' in str(c['body']) for c in chapters):
            options.append(dict(name='图解优先',description='图形先行，给推导和图表更多横向空间。',direction='plate'))
    if not isinstance(options,list) or len(options) not in (2,3):
        raise ValueError('directions.json 需要两至三项候选')
    result=[]
    for item in options:
        if not isinstance(item,dict) or not all(isinstance(item.get(k),str) and item[k].strip() for k in ('name','description')):
            raise ValueError('每个方案需填写 name 与 description')
        layout=validate(dict(title=title,direction=item.get('direction'),chapters=item.get('chapters',{})),title,names)
        if any(v['layout']==layout for v in result):raise ValueError('候选方案重复')
        result.append(dict(name=item['name'],description=item['description'],layout=layout))
    def density(c):
        body=c['body']
        return sum(len(str(b)) if isinstance(b,str) else len(json.dumps(b,ensure_ascii=False)) for b in body)+sum(220 for b in body if isinstance(b,dict) or str(b).startswith('{{'))
    return dict(title=title,options=result,selected=selected,sections=names,
        dense=max(range(len(chapters)),key=lambda i:density(chapters[i])),
        steps=[len(c['slides']) for c in chapters],
        fields=dict(direction=DIRECTIONS,reading=READING,stage=STAGE))

def preview(assets,page,meta,dump):
    content=dump(dict(**meta,page=page)).replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    template=(assets/'studio.html').read_text(encoding='utf-8')
    return template.replace('@@PAYLOAD@@',content)
