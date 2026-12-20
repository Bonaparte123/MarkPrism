
const $=id=>document.getElementById(id);
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const refs=doc.refs||[], num=i=>String(i+1).padStart(2,'0');
const draft=doc.chapters.some(c=>c.pending);
const rich=s=>esc(s).replace(/[*][*]([^*]+)[*][*]/g,'<b>$1</b>').replace(/\[(\d+)\]/g,(x,n)=>refs[n-1]?`<sup><a href="#ref${n}">${x}</a></sup>`:x).replace(/\n/g,'<br>');
function art(key){
 if(!key)return '';
 if(doc.images[key])return `<figure><img src="${doc.images[key]}" alt="随文插图"></figure>`;
 if(!Object.hasOwn(visual,key))throw Error('未实现的图示 '+key);
 return visual[key]();
}
function block(x){
 if(typeof x==='string'){
  const marker=x.match(/^\{\{([\w-]+)\}\}$/);
  if(marker)return art(marker[1]);
  if(x.startsWith('### '))return '<h3>'+rich(x.slice(4))+'</h3>';
  if(x.startsWith('- '))return '<ul>'+x.slice(2).split('\n- ').map(t=>'<li>'+rich(t)+'</li>').join('')+'</ul>';
  return '<p>'+rich(x)+'</p>';
 }
 if(x.table)return `<table><caption>${esc(x.table)}</caption><thead><tr>${x.head.map(t=>'<th>'+esc(t)+'</th>').join('')}</tr></thead><tbody>${x.rows.map(r=>'<tr>'+r.map(t=>'<td>'+rich(t)+'</td>').join('')+'</tr>').join('')}</tbody></table>`;
 return '<blockquote>'+rich(x.quote)+'</blockquote>';
}
const tag=doc.subject||'课程报告', badge=draft?'待审核稿　·　':'';
const brief=c=>c.pending?`<p class="alert">尚未核实 · ${esc(c.pending)}</p>`:'';
const biblio=refs.map(([t,u],i)=>`<li id="ref${i+1}">${esc(t)} ${/^https?:\/\//.test(u)?`<a target="_blank" rel="noopener noreferrer" href="${esc(u)}">${esc(u)}</a>`:''}</li>`).join('');
const number=i=>doc.config?.numbered?`<small>${num(i)}</small>`:'';
const toc=doc.chapters.map((c,i)=>`<a href="#sec${i}">${number(i)}${esc(c.title)}</a>`).join('')+(refs.length?'<a href="#refs">参考文献</a>':'');
document.body.dataset.theme=doc.theme||'default';
$('top').innerHTML=`<div class="cover wrap"><div class="intro"><div class="label">${badge}${esc(tag)}</div><h1>${esc(doc.title)}</h1><p>${rich(doc.lead||'')}</p></div>${doc.art?'<div class="hero">'+art(doc.art)+'</div>':''}</div>
<nav id="index" class="wrap"><b>目录</b>${toc}</nav>
<article class="wrap">${doc.chapters.map((c,i)=>`<section id="sec${i}" tabindex="-1" class="${c.page?'fresh':''}"><h2>${number(i)}${esc(c.title)}</h2>${brief(c)+c.body.map(block).join('')}</section>`).join('')}
${refs.length?`<section id="refs"><h2>参考文献</h2><ol class="refs">${biblio}</ol></section>`:''}</article>`;
$('links').innerHTML='<a href="#top">回到开头</a>'+toc;
const contents=$('contents');
document.addEventListener('click',e=>{
 if(!contents.contains(e.target)||e.target.closest('#links a'))contents.open=false;
});
document.addEventListener('keydown',e=>{
 if(contents.open&&e.key==='Escape'){contents.open=false;contents.querySelector('summary').focus()}
});
new IntersectionObserver(([e])=>{$('running').hidden=e.boundingClientRect.bottom>54},
 {rootMargin:'-54px 0px 0px 0px'}).observe(document.querySelector('.intro h1'));
for(const a of document.querySelectorAll('sup a')){
 const index=Number(a.hash.slice(4))-1;
 a.title=refs[index][0];
}
if(typeof visual.mount==='function')visual.mount();
const selected=doc.layout;
const chapterStyle=c=>Object.hasOwn(selected.chapters,c.title)?selected.chapters[c.title]:{};
document.body.dataset.direction=selected.direction;
const readingDefaults={original:'native',folio:'margin',plate:'figure'};
doc.chapters.forEach((c,i)=>{
 const section=$('sec'+i);
 section.dataset.reading=chapterStyle(c).reading||readingDefaults[selected.direction];
 section.dataset.chapter=c.title;
});
const slides=[[doc.title,doc.lead||'',doc.art],...doc.chapters.flatMap((c,i)=>c.slides.map(s=>[...s.slice(0,2),s[2],c.pending,false,i]))];
for(let i=0;i<refs.length;i+=3)slides.push(['参考文献',refs.slice(i,i+3).map(([t],j)=>'['+(i+j+1)+'] '+t).join('\n\n'),'','',true]);

let pos=0;
function show(i){
 if(visual.stop)visual.stop();
 pos=Math.max(0,Math.min(slides.length-1,i));
 const [h,t,k,issue,isRef,index]=slides[pos];
 const chapter=doc.chapters[index];
 const direction=selected.direction;
 $('scene').dataset.chapter=chapter?.title||'';
 $('scene').dataset.stage=chapter?chapterStyle(chapter).stage||(direction==='plate'?'reverse':direction==='folio'?'center':'native'):'native';
 $('topic').textContent=badge+tag;
 $('step').textContent=num(pos)+' / '+slides.length;
 $('scene').dataset.figure=k||'';
 $('scene').className=(pos===0?'opening ':'')+(k?'split ':'')+(isRef?'bibliography':'');
 $('scene').innerHTML=`<div><h1>${esc(h)}</h1><p>${esc(t).replace(/\n/g,'<br>')}</p>${issue?'<p class="alert">尚未核实 · '+esc(issue)+'</p>':''}</div>`+(k?'<div class="graphic">'+art(k)+'</div>':'');
 $('progress').style.width=(pos+1)/slides.length*100+'%';
 $('back').disabled=!pos;
 $('next').textContent=pos===slides.length-1?'结束':'下一步';
 if(visual.enter)visual.enter(k);
}
const stage=$('stage');
function resize(){$('surface').style.transform=`translate(-50%,-50%) scale(${Math.min(innerWidth/1280,innerHeight/720)})`}
function leave(){
 if(visual.stop)visual.stop();
 stage.hidden=true; document.body.classList.remove('showing');
 $('scene').replaceChildren();
 if(document.fullscreenElement)document.exitFullscreen().catch(()=>{});
}
$('start').onclick=()=>{
 stage.hidden=false;document.body.classList.add('showing');resize();show(0);
 document.documentElement.requestFullscreen?.().catch(()=>{});
 $('exit').focus({preventScroll:true});
};
window.addEventListener('resize',resize);
document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement&&!stage.hidden)leave();resize()});
$('exit').onclick=leave;
$('next').onclick=()=>pos===slides.length-1?leave():show(pos+1);
$('back').onclick=()=>show(pos-1);
window.addEventListener('keydown',e=>{
 if(stage.hidden||e.ctrlKey||e.altKey||e.metaKey)return;
 const key=e.key;
 if(e.target.matches('input,textarea,select')&&!['PageDown','PageUp','Escape'].includes(key))return;
 if(['PageDown','ArrowRight','ArrowDown',' ','Enter','PageUp','ArrowLeft','ArrowUp','Escape','Home','End'].includes(key)){
 e.preventDefault();if(e.repeat)return;
 if(key==='Escape')leave();
 else if(key==='Home'||key==='End')show(key==='Home'?0:slides.length-1);
 else if(['PageUp','ArrowLeft','ArrowUp'].includes(key))show(pos-1);
 else $('next').click();
 }
});
