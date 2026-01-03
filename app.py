import os
import hashlib
from flask import Flask, request, jsonify, send_from_directory, render_template_string

# 可选导入 Pillow 用于生成缩略图
try:
    from PIL import Image  # type: ignore
    PIL_AVAILABLE = True
except Exception:
    PIL_AVAILABLE = False

app = Flask(__name__)
# 新增：程序目录下的记录与缩略图缓存根目录
APP_ROOT = os.path.dirname(os.path.abspath(__file__))
RECORDS_DIR = os.path.join(APP_ROOT, '.do-image')
THUMBS_DIR = os.path.join(RECORDS_DIR, 'thumbs')
os.makedirs(RECORDS_DIR, exist_ok=True)
os.makedirs(THUMBS_DIR, exist_ok=True)

SUPPORTED_EXT = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp'}

state = {
    'source_dir': '',
    'dest_dir': '',
    'cursor': 0,
    'all_files': [],
    'processed': set(),
    'last_batch': [],
    'undo_stack': [],  # 记录已移动的项目以支持撤销
}

HTML = """
<!doctype html>
<html>
<head>
  <meta charset='utf-8'>
  <meta name='viewport' content='width=device-width, initial-scale=1'>
  <title>图片筛选器</title>
  <style>
    :root{
      --bg:#0b0f14; --panel:#0f172a; --muted:#475569; --muted-2:#1f2937; --text:#e6edf3; --primary:#2563eb; --good:#22c55e; --hover:#1e293b; --danger:#ef4444;
    }
    *{box-sizing:border-box}
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, 'Noto Sans', 'PingFang SC', 'Microsoft YaHei', sans-serif; margin: 0; background: var(--bg); color: var(--text); }
    header { display:flex; gap:12px; align-items:center; flex-wrap:wrap; padding:12px 16px; background:#0d1424; position:sticky; top:0; z-index:3; border-bottom:1px solid var(--muted-2); box-shadow:0 4px 16px rgba(0,0,0,.25); }
    .group{display:flex; align-items:center; gap:8px; background:var(--panel); border:1px solid var(--muted-2); padding:6px 8px; border-radius:10px;}
    .group label{color:#9ca3af; font-size:12px}
    input[type=text] { width: 24rem; max-width: 46vw; padding:6px 8px; border-radius:8px; border:1px solid var(--muted-2); background:#0b1220; color:var(--text); }
    input[type=number]{ width:6rem; padding:6px 8px; border-radius:8px; border:1px solid var(--muted-2); background:#0b1220; color:var(--text); }
    button { padding:8px 12px; border:none; border-radius:8px; background:var(--primary); color:white; cursor:pointer; transition:all .15s ease; }
    button:hover{ filter:brightness(1.05); transform:translateY(-1px) }
    button.secondary { background:#334155; }
    button.ghost { background:transparent; border:1px solid var(--muted-2); color:#cbd5e1; }
    button:disabled { opacity:.6; cursor:not-allowed; }

    .toolbar { padding:8px 16px; display:flex; gap:12px; align-items:center; color:#9ca3af; border-bottom:1px solid var(--muted-2); background:linear-gradient(180deg, rgba(255,255,255,.02), transparent); position:sticky; top:64px; z-index:2; }

    /* Masonry 瀑布流布局（CSS columns 实现） */
    .grid { column-count: 5; column-gap: 14px; padding:16px; }
    @media (max-width: 1400px){ .grid{ column-count:4 } }
    @media (max-width: 1100px){ .grid{ column-count:3 } }
    @media (max-width: 800px){ .grid{ column-count:2 } }
    @media (max-width: 520px){ .grid{ column-count:1 } }

    .card { break-inside: avoid; margin: 0 0 14px; background:var(--panel); border:1px solid var(--muted-2); border-radius:12px; overflow:hidden; position:relative; box-shadow: 0 8px 20px rgba(0,0,0,.25); transition: transform 0.2s ease, box-shadow 0.2s ease; }
    .card:hover { transform: translateY(-4px); box-shadow: 0 12px 24px rgba(0,0,0,.4); z-index: 1; }
    .thumb { width:100%; height:auto; display:block; background:#111827; }
    .info-bar { position:absolute; left:8px; bottom:8px; right:8px; display:flex; flex-direction:column; gap:2px; pointer-events:none; }
    .name { background:rgba(0,0,0,.6); padding:4px 8px; border-radius:6px; font-size:12px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; align-self:flex-start; max-width:100%; }
    .resolution { background:rgba(0,0,0,.6); padding:2px 6px; border-radius:4px; font-size:10px; color:#cbd5e1; align-self:flex-start; }
    .selected { outline:3px solid var(--good); }
    .focus { outline:3px solid #60a5fa; }
    .fadeout { opacity:0; transform: scale(.96); transition: opacity .22s ease, transform .22s ease; }

    /* 预览 Modal */
    .preview-modal { position:fixed; inset:0; background:rgba(0,0,0,0.9); z-index:100; display:none; flex-direction:column; align-items:center; justify-content:center; }
    .preview-container { width:100%; height:100%; overflow:auto; display:flex; /* 移除 align-items/justify-content 以支持 margin:auto */ }
    .preview-img { max-width:100%; max-height:100%; object-fit:contain; cursor:zoom-in; transition: transform 0.2s ease; margin:auto; display:block; }
    .preview-img.zoom { max-width:none; max-height:none; object-fit:none; cursor:zoom-out; align-self:flex-start; margin:auto; }
    .preview-close { position:absolute; top:20px; right:30px; color:white; font-size:32px; cursor:pointer; z-index:101; background:rgba(0,0,0,0.5); width:48px; height:48px; border-radius:50%; display:flex; align-items:center; justify-content:center; }
    .preview-close:hover { background:rgba(255,255,255,0.2); }

    /* 保留占位与淡出（针对图片元素） */
    .thumb.fadeout { opacity:.2; filter:saturate(.4); transition: opacity .18s ease; }
    .card.placeholder { display:flex; align-items:center; justify-content:center; border:1px dashed var(--muted-2); background:#0c1220; color:#94a3b8; }
    .placeholder-inner { opacity:.75; font-size:12px; padding:16px; }
    .delete-selected {
      border: 3px solid #ff4444 !important;
      background: rgba(255, 68, 68, 0.1);
    }
    .delete-selected img {
      opacity: 0.7;
    }
    .batch-delete-container {
      margin: 10px 0;
      text-align: center;
    }
    .batch-delete-btn {
      background: #ff4444;
      color: white;
      border: none;
      padding: 10px 20px;
      border-radius: 5px;
      cursor: pointer;
      font-size: 16px;
      display: none;
    }
    .batch-delete-btn:hover {
      background: #cc3333;
    }
    .batch-delete-btn:disabled {
      background: #ccc;
      cursor: not-allowed;
    }
    footer { position:sticky; bottom:0; background:rgba(11,15,20,.7); backdrop-filter: blur(8px); border-top:1px solid var(--muted-2); padding:10px 16px; display:flex; justify-content:space-between; align-items:center; }
    .kbd { border:1px solid #334155; padding:2px 6px; border-radius:6px; background:#0b1220; }

    /* 目录选择器 Modal */
    .modal-backdrop{position:fixed; inset:0; background:rgba(0,0,0,.45); display:none; align-items:center; justify-content:center; z-index:50}
    .modal{width:min(920px, 90vw); height:min(72vh, 720px); background:var(--panel); border:1px solid var(--muted-2); border-radius:14px; overflow:hidden; display:flex; flex-direction:column}
    .modal header{position:unset; box-shadow:none; border-bottom:1px solid var(--muted-2); background:rgba(13,20,36,.8)}
    .modal .body{display:flex; gap:12px; padding:12px; height:100%;}
    .sidebar{width:220px; border-right:1px solid var(--muted-2); padding-right:8px}
    .content{flex:1; min-width:0; display:flex; flex-direction:column}
    .list{flex:1; overflow:auto; border:1px solid var(--muted-2); border-radius:10px;}
    .row{display:flex; align-items:center; gap:8px; padding:8px 10px; border-bottom:1px solid #0b1220; cursor:pointer}
    .row:hover{background:var(--hover)}
    .crumbs{display:flex; flex-wrap:wrap; gap:6px; padding:6px 0; color:#9ca3af}
    .crumb{cursor:pointer; color:#cbd5e1}
  </style>
</head>
<body>
  <header>
     <div class="group">
       <label>来源</label>
       <input id="src" type="text" placeholder="例如 D:\\Photos" />
       <button class="ghost" id="pick-src">选择</button>
     </div>
     <div class="group">
       <label>目标</label>
       <input id="dst" type="text" placeholder="例如 D:\\Selected" />
       <button class="ghost" id="pick-dst">选择</button>
     </div>
     <div class="group">
       <label>每批数量</label>
       <input id="size" type="number" min="1" max="200" step="1" value="10" />
     </div>
     <div class="group">
       <label>模式</label>
       <select id="mode" style="padding:6px 8px; border-radius:8px; border:1px solid var(--muted-2); background:#0b1220; color:var(--text);">
         <option value="select">筛选模式</option>
         <option value="delete">删除模式</option>
       </select>
     </div>
     <div class="group">
       <label>排序</label>
       <select id="sort" style="padding:6px 8px; border-radius:8px; border:1px solid var(--muted-2); background:#0b1220; color:var(--text);">
         <option value="time_desc">加入时间（新→旧）</option>
         <option value="time_asc">加入时间（旧→新）</option>
         <option value="name_asc">文件名（A→Z）</option>
         <option value="name_desc">文件名（Z→A）</option>
       </select>
     </div>
     <button id="apply">应用</button>
     <button id="next" class="secondary">下一批 (N)</button>
     <button id="undo" class="ghost">撤销 (Z)</button>
     <span id="info"></span>
   </header>
  <div class="toolbar">

    <span id="batchTips">每批显示 10 张。筛选模式：点击图片=选中并移动。删除模式：点击图片=删除文件。按 N 键或 → 下一页，← 上一页。Enter=选中当前高亮。Space=查看大图。支持断点续读。</span>
   </div>
   
   <div class="batch-delete-container">
     <button id="batchDeleteBtn" class="batch-delete-btn" onclick="confirmBatchDelete()">删除选中的图片</button>
   </div>
   <main class="grid" id="grid"></main>
   
   <!-- 图片预览 Modal -->
   <div id="previewModal" class="preview-modal">
     <div class="preview-close" id="closePreviewBtn">&times;</div>
     <div class="preview-container" id="previewContainer">
       <img id="previewImg" class="preview-img" src="" alt="预览" />
     </div>
   </div>

  <footer>
    <div>
      <span class="kbd">←</span> 上一页 <span class="kbd">→</span> 下一页

      <span class="kbd">Enter</span> 选中
      <span class="kbd">Space</span> 预览
      <span class="kbd">N</span> 下一批
      <span class="kbd">Z</span> 撤销
      <span class="kbd">Del</span> 删除选中
    </div>
    <div id="progress"></div>
  </footer>

  <!-- 目录选择器 Modal -->
  <div class="modal-backdrop" id="pickerBackdrop">
    <div class="modal">
      <header>
        <div style="display:flex; align-items:center; justify-content:space-between; width:100%">
          <div style="display:flex; gap:12px; align-items:center;">
            <strong>选择文件夹</strong>
            <span id="currentPath" style="color:#94a3b8; font-size:12px"></span>
          </div>
          <div style="display:flex; gap:8px; align-items:center;">
            <button id="chooseThis" class="secondary">选择此文件夹</button>
            <button id="closePicker" class="ghost">关闭</button>
          </div>
        </div>
      </header>
      <div class="body">
        <div class="sidebar">
          <div style="color:#9ca3af; font-size:12px; margin-bottom:6px">快速访问</div>
          <div id="driveList" class="list"></div>
        </div>
        <div class="content">
          <div class="crumbs" id="crumbs"></div>
          <div id="dirList" class="list"></div>
        </div>
      </div>
    </div>
  </div>

<script>
const grid = document.getElementById('grid');
const info = document.getElementById('info');
let initialTotal = null; // 记录本次会话初始化时的总数（固定不随删除变化）
const progress = document.getElementById('progress');
const sizeInput = document.getElementById('size');
  const batchTips = document.getElementById('batchTips');
  const srcInput = document.getElementById('src');
   const dstInput = document.getElementById('dst');
   const modeSelect = document.getElementById('mode');
   const sortSelect = document.getElementById('sort');
  let pageSize = 10;
   let activeIndex = -1;
   let pageIndex = 0; // 当前页（从 0 开始）
   let resumeKey = '';
   let currentMode = 'select'; // 当前模式：'select' 或 'delete'
   let globalDeleteSelection = new Set(); // 全局删除选择状态，保存相对路径
   let hoveredCardSrc = null; // 当前鼠标悬停的图片路径
   let sortValue = 'time_desc';

function makeResumeKey(src, dst){ return `resume::${src}::${dst}`; }
 
 function updateBatchTips(){
    const modeText = currentMode === 'select' ? '筛选模式：点击图片=选中并移动' : '删除模式：点击图片=选择待删除';
    batchTips.textContent = `每批显示 ${pageSize} 张。${modeText}。按 N 键或 → 下一页，← 上一页。Enter=选中当前高亮。Space=查看大图。${currentMode === 'delete' ? 'Del=删除选中。' : ''}支持断点续读。`;
    
    // 更新删除按钮显示状态
    updateBatchDeleteButton();
  }

sizeInput.addEventListener('change', ()=>{
  const v = parseInt(sizeInput.value||'10');
  pageSize = Math.max(1, Math.min(200, isNaN(v)?10:v));
  sizeInput.value = String(pageSize);
  localStorage.setItem('pageSize', String(pageSize));
  updateBatchTips();
});

// 首次加载时恢复上次的路径与批量大小
 (function initPersisted(){
   const lastSrc = localStorage.getItem('srcPath');
   const lastDst = localStorage.getItem('dstPath');
   const lastSize = localStorage.getItem('pageSize');
   const lastMode = localStorage.getItem('currentMode');
   const lastSort = localStorage.getItem('sortValue');
   if (lastSrc) srcInput.value = lastSrc;
   if (lastDst) dstInput.value = lastDst;
   if (lastSize) {
     const v = parseInt(lastSize);
     if(!isNaN(v)) { pageSize = Math.max(1, Math.min(200, v)); sizeInput.value = String(pageSize); }
   }
   if (lastMode && (lastMode === 'select' || lastMode === 'delete')) {
     currentMode = lastMode;
     modeSelect.value = currentMode;
   }
   if (lastSort && ['time_desc','time_asc','name_asc','name_desc'].includes(lastSort)) {
     sortValue = lastSort;
     sortSelect.value = sortValue;
   } else {
     sortSelect.value = sortValue;
   }
   updateBatchTips();
 })();

// 输入变更时持久化
 srcInput.addEventListener('change', ()=> localStorage.setItem('srcPath', srcInput.value.trim()));
 dstInput.addEventListener('change', ()=> localStorage.setItem('dstPath', dstInput.value.trim()));
 
 // 模式切换事件监听
  modeSelect.addEventListener('change', ()=>{
    currentMode = modeSelect.value;
    localStorage.setItem('currentMode', currentMode);
    updateBatchTips();
    // 清除之前的选择状态
    clearDeleteSelections();
    // 如果已经初始化过，重新加载当前页面以切换数据源
    if(resumeKey) {
      loadPage(pageIndex);
    }
  });
 // 排序切换事件
 sortSelect.addEventListener('change', ()=>{
   sortValue = sortSelect.value;
   localStorage.setItem('sortValue', sortValue);
   if(resumeKey){
     loadPage(pageIndex);
   }
 });

// 页面加载后自动恢复会话（如果已配置过 src/dst）
window.addEventListener('load', ()=>{
  const s = localStorage.getItem('srcPath');
  const d = localStorage.getItem('dstPath');
  const savedMode = localStorage.getItem('currentMode') || 'select';
  if(savedMode === 'delete'){
    if(s){ apply(); }
  } else {
    if(s && d){ apply(); }
  }
});
async function apply() {
  const source = document.getElementById('src').value.trim();
  const dest = document.getElementById('dst').value.trim();
  const mode = currentMode || (localStorage.getItem('currentMode') || 'select');
  if(!source) { alert('请填写来源文件夹'); return; }
  if(mode !== 'delete' && !dest) { alert('请填写目标文件夹'); return; }
  // 保存最近使用路径
  localStorage.setItem('srcPath', source);
  if(dest){ localStorage.setItem('dstPath', dest); }
  // 生成并保存本次会话的恢复键（删除模式下允许空目标）
  resumeKey = makeResumeKey(source, dest || '');
  localStorage.setItem('resumeKey', resumeKey);
  const res = await fetch('/init', {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({ source, dest, mode })
  });
  const data = await res.json();
  if(!res.ok){ alert(data.error||'初始化失败'); return; }
  // 只在没有历史记录时写入初始总数；否则沿用历史初始总数
  const savedInitial = parseInt(localStorage.getItem('initialTotal@'+resumeKey) || '');
  if(!isNaN(savedInitial) && savedInitial > 0){
    initialTotal = savedInitial;
  } else {
    initialTotal = data.total;
    localStorage.setItem('initialTotal@'+resumeKey, String(initialTotal));
  }
  info.textContent = `共 ${initialTotal} 张图片`;
  // 从本地恢复上次浏览到的页码
  let savedIdx = parseInt(localStorage.getItem('pageIndex@'+resumeKey)||'0');
  if(isNaN(savedIdx) || savedIdx<0) savedIdx=0;
  pageIndex = savedIdx;
  loadPage(pageIndex);
}
 

async function loadPage(idx){
  if(idx < 0) return;
  // 根据当前模式决定请求参数
  const modeParam = currentMode === 'delete' ? '&mode=delete' : '';
  const res = await fetch(`/batch_page?size=${pageSize}&page=${idx}${modeParam}&sort=${encodeURIComponent(sortValue)}`);
  const data = await res.json();
  if(!res.ok){ alert(data.error||'加载失败'); return; }
  if(data.items.length===0 && idx>0){
    // 若该页为空，尝试回退到上一页
    return await loadPage(idx - 1);
  }
  pageIndex = idx;
  if(resumeKey){ localStorage.setItem('pageIndex@'+resumeKey, String(pageIndex)); }
  render(data.items, data.position, data.total, data.remaining);
}

async function loadNext(){ await loadPage(pageIndex + 1); }
async function loadPrev(){ if(pageIndex>0) await loadPage(pageIndex - 1); }
 
 function getCards(){ return Array.from(grid.children); }
 
 function focusCard(idx){
   const cards = getCards();
   cards.forEach(c=>c.classList.remove('focus'));
   if(cards.length===0){ activeIndex=-1; return; }
   const clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
   let i = clamp(idx, 0, cards.length-1);
   // 优先向前查找第一个可选图片（含有 img 的卡片）
   while(i < cards.length && !cards[i].querySelector('img')) i++;
   if(i >= cards.length){
     // 向后回溯查找
     i = clamp(idx, 0, cards.length-1);
     while(i >= 0 && !cards[i].querySelector('img')) i--;
     if(i < 0){ activeIndex=-1; return; }
   }
   activeIndex = i;
   cards[activeIndex].classList.add('focus');
   cards[activeIndex].scrollIntoView({block:'nearest'});
 }

// 获取图片相对路径的辅助函数
function getImageRelPath(img) {
  const src = img.src;
  const pathParam = src.split('path=')[1];
  if (!pathParam) return '';
  return decodeURIComponent(pathParam.split('&')[0]);
}

function selectActive(){
  const cards = getCards();
  if(cards.length===0){ activeIndex=-1; return; }
  let i = activeIndex>=0? activeIndex: 0;
  for(let step=0; step<cards.length; step++){
    const img = cards[i].querySelector('img');
    if(img){
      // 删除模式下只标记选中
        if(currentMode === 'delete') {
          const card = cards[i];
          const img = card.querySelector('img');
          if(img) {
            const relPath = getImageRelPath(img);
            if(globalDeleteSelection.has(relPath)) {
              // 取消选择
              globalDeleteSelection.delete(relPath);
              card.classList.remove('selected', 'delete-selected');
            } else {
              // 添加选择
              globalDeleteSelection.add(relPath);
              card.classList.add('selected', 'delete-selected');
            }
            updateBatchDeleteButton();
          }
          return;
        }
       img.click(); 
       return; 
    }
    i = (i+1) % cards.length;
  }
}



// 更新批量删除按钮状态
  function updateBatchDeleteButton() {
    const deleteBtn = document.getElementById('batchDeleteBtn');
    if(currentMode === 'delete') {
      const selectedCount = globalDeleteSelection.size;
      deleteBtn.style.display = 'inline-block';
      deleteBtn.textContent = selectedCount > 0 ? `删除选中的 ${selectedCount} 张图片` : '删除选中的图片';
      deleteBtn.disabled = selectedCount === 0;
    } else {
      deleteBtn.style.display = 'none';
    }
  }

// 清除删除选择状态
  function clearDeleteSelections() {
    globalDeleteSelection.clear();
    document.querySelectorAll('.delete-selected').forEach(card => {
      card.classList.remove('delete-selected');
      card.classList.remove('selected');
    });
    updateBatchDeleteButton();
  }

// 删除模式：切换选择的工具函数
  function toggleDelete(card, relPath) {
    if(globalDeleteSelection.has(relPath)) {
      globalDeleteSelection.delete(relPath);
      card.classList.remove('selected', 'delete-selected');
    } else {
      globalDeleteSelection.add(relPath);
      card.classList.add('selected', 'delete-selected');
    }
    updateBatchDeleteButton();
  }

// 批量删除确认
async function confirmBatchDelete() {
  if(globalDeleteSelection.size === 0) return;
  
  const confirmed = confirm(`确定要删除选中的 ${globalDeleteSelection.size} 张图片吗？\n\n此操作将同时删除图片文件和对应的txt文件，且无法撤销。`);
  if(!confirmed) return;
  
  const deleteBtn = document.getElementById('batchDeleteBtn');
  deleteBtn.disabled = true;
  deleteBtn.textContent = '删除中...';
  
  let successCount = 0;
  let failCount = 0;
  
  // 遍历全局选择状态中的所有图片路径
  for(const relPath of globalDeleteSelection) {
    try {
      const res = await fetch('/delete', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({rel: relPath})
      });
      
      if(res.ok) {
        // 删除成功，从全局状态中移除
        globalDeleteSelection.delete(relPath);
        
        // 如果当前页面有对应的卡片，转换为占位符
        const currentCards = document.querySelectorAll('.card');
        for(const card of currentCards) {
          const img = card.querySelector('img');
          if(img && getImageRelPath(img) === relPath) {
            const prevHeight = card.getBoundingClientRect().height;
            card.style.height = prevHeight + 'px';
            card.style.minHeight = prevHeight + 'px';
            card.style.transition = 'opacity 0.2s ease-out';
            card.style.opacity = '0.3';
            
            setTimeout(() => {
              while(card.firstChild) {
                card.removeChild(card.firstChild);
              }
              card.classList.remove('delete-selected', 'selected');
              card.classList.add('placeholder');
              const ph = document.createElement('div');
              ph.className = 'placeholder-inner';
              ph.textContent = '已删除';
              card.appendChild(ph);
            }, 200);
            break;
          }
        }
        
        successCount++;
      } else {
        failCount++;
      }
    } catch(e) {
      console.error('删除失败:', e);
      failCount++;
    }
  }
  
  // 重置按钮状态
  setTimeout(() => {
    updateBatchDeleteButton();
    if(failCount > 0) {
      alert(`删除完成。成功: ${successCount} 张，失败: ${failCount} 张`);
    } else {
      alert(`成功删除 ${successCount} 张图片`);
    }
    // 按用户需求，删除后保留占位，不刷新当前页面
    // 同时刷新进度/剩余数
    updateProgress();
  }, 500);
}

async function undo(){
  const r = await fetch('/undo_last', {method:'POST',});
  if(!r.ok){
    const err = await r.json().catch(()=>({error:'撤销失败'}));
    alert(err.error||'撤销失败');
    return;
  }
  const data = await r.json();
  if(data && data.item){
    const card = makeCard(data.item);
    grid.prepend(card);
    focusCard(0);
    updateProgress();
  }
}

updateBatchTips();

document.getElementById('apply').addEventListener('click', apply);


document.getElementById('next').addEventListener('click', ()=>loadNext());
 
 document.getElementById('undo').addEventListener('click', ()=>undo());
 
 document.addEventListener('keydown', (e)=>{
   if(e.key==='n' || e.key==='N'){ e.preventDefault(); loadNext(); }
   else if(e.key==='Enter'){ e.preventDefault(); selectActive(); }
   else if(e.key===' '){
      e.preventDefault();
      // 空格键打开预览：优先使用鼠标悬停的图片，否则使用键盘高亮的图片
      if (hoveredCardSrc) {
        openPreview(hoveredCardSrc);
      } else if(activeIndex >= 0) {
        const cards = getCards();
        const img = cards[activeIndex].querySelector('img');
        if(img) openPreview(img.src);
      }
   }

  else if(e.key==='ArrowLeft'){ e.preventDefault(); loadPrev(); }
  else if(e.key==='ArrowRight'){ e.preventDefault(); loadNext(); }
   else if(e.key==='z' || e.key==='Z'){ e.preventDefault(); undo(); }
   else if(e.key === 'Delete'){
     if(currentMode === 'delete'){
       e.preventDefault();
       if(globalDeleteSelection.size > 0){
         confirmBatchDelete();
       } else {
         // 若尚未选中，尝试对当前高亮项进行选择后立即删除
         const before = globalDeleteSelection.size;
         selectActive();
         if(globalDeleteSelection.size > before){
           confirmBatchDelete();
         }
       }
     }
   }
 });

// 目录选择器逻辑
const pickerBackdrop = document.getElementById('pickerBackdrop');
const dirList = document.getElementById('dirList');
const driveList = document.getElementById('driveList');
const crumbs = document.getElementById('crumbs');
const currentPathEl = document.getElementById('currentPath');
let pickerTarget = null; // 'src' 或 'dst'
let currentPath = '';

function openPicker(target){
  pickerTarget = target;
  pickerBackdrop.style.display = 'flex';
  loadDrives();
  listDir('');
}
function closePicker(){ pickerBackdrop.style.display = 'none'; }

document.getElementById('pick-src').addEventListener('click', ()=>openPicker('src'));
document.getElementById('pick-dst').addEventListener('click', ()=>openPicker('dst'));
document.getElementById('closePicker').addEventListener('click', closePicker);
document.getElementById('chooseThis').addEventListener('click', ()=>{
  if(!pickerTarget) return;
  document.getElementById(pickerTarget).value = currentPath || '';
  // 同步写入本地持久化
  if(pickerTarget==='src') localStorage.setItem('srcPath', currentPath || '');
  if(pickerTarget==='dst') localStorage.setItem('dstPath', currentPath || '');
  closePicker();
});

async function loadDrives(){
  const res = await fetch('/list_dir');
  const data = await res.json();
  driveList.innerHTML='';
  (data.drives||[]).forEach(d=>{
    const row = document.createElement('div');
    row.className='row'; row.textContent = d;
    row.addEventListener('click', ()=> listDir(d));
    driveList.appendChild(row);
  })
}

async function listDir(path=''){
  const res = await fetch('/list_dir' + (path!==''? ('?path=' + encodeURIComponent(path)) : ''));
  const data = await res.json();
  currentPath = data.path || '';
  currentPathEl.textContent = currentPath || '(选择磁盘)';

  // 面包屑
  crumbs.innerHTML='';
  if(currentPath){
    const parts = currentPath.split('\\\\').filter(Boolean);
    let acc = '';
    if(currentPath.includes(':')){ acc = parts.shift() + '\\\\';
      const rootCrumb = document.createElement('span');
      rootCrumb.className='crumb'; rootCrumb.textContent = acc;
      rootCrumb.addEventListener('click', ()=> listDir(acc));
      crumbs.appendChild(rootCrumb);
    }
    let pathAcc = acc;
    parts.forEach((p,i)=>{
      pathAcc = pathAcc + (i? '\\\\' : '') + p;
      const c = document.createElement('span'); c.className='crumb'; c.textContent = p;
      c.addEventListener('click', ()=> listDir(pathAcc));
      crumbs.appendChild(document.createTextNode(' / '));
      crumbs.appendChild(c);
    });
  }

  // 目录列表
  dirList.innerHTML='';
  if(data.parent){
    const up = document.createElement('div');
    up.className='row'; up.textContent = '↩ 上级目录';
    up.addEventListener('click', ()=> listDir(data.parent));
    dirList.appendChild(up);
  }
  (data.entries||[]).forEach(e=>{
    if(e.type!=='dir') return;
    const row = document.createElement('div'); row.className='row';
    row.textContent = e.name;
    row.addEventListener('click', ()=> listDir(e.path));
    dirList.appendChild(row);
  });
}

// 渲染图片卡片
function render(items, position, total, remaining) {
  grid.innerHTML = '';
  activeIndex = -1;
  
  items.forEach((item, idx) => {
    const card = makeCard(item);
    grid.appendChild(card);
    
    // 在删除模式下恢复选中状态
    if(currentMode === 'delete' && globalDeleteSelection.has(item.rel)) {
      card.classList.add('selected', 'delete-selected');
    }
  });
  
  // 添加占位卡片填充空白
  const placeholderCount = Math.max(0, pageSize - items.length);
  for(let i = 0; i < placeholderCount; i++) {
    const placeholder = document.createElement('div');
    placeholder.className = 'card placeholder';
    placeholder.innerHTML = '<div class="placeholder-inner">无更多图片</div>';
    grid.appendChild(placeholder);
  }
  
  // 直接使用当前页返回的数据更新进度，确保翻页后立即变化
  if(typeof position === 'number' && typeof total === 'number' && typeof remaining === 'number'){
    progress.textContent = `进度: ${position}/${total} (剩余 ${remaining})`;
    // 同步顶部信息：固定初始总数 + 当前剩余
    if(initialTotal != null){
      info.textContent = `共 ${initialTotal} 张图片（剩余 ${remaining} 张）`;
    }
  } else {
    // 兜底：若缺参数则请求一次状态
    updateProgress();
  }
  
  // 更新删除按钮状态（翻页后可能需要更新计数）
  if(currentMode === 'delete') {
    updateBatchDeleteButton();
  }
  
  if(items.length > 0) focusCard(0);
}

// 创建图片卡片
 function makeCard(item) {
   const card = document.createElement('div');
   card.className = 'card';
   
   const img = document.createElement('img');
   img.className = 'thumb';
   const modeParam = currentMode === 'delete' ? '&mode=delete' : '';
   img.src = `/thumb?path=${encodeURIComponent(item.rel)}${modeParam}`;
   img.alt = item.name;
   img.loading = 'lazy';
   
   const infoBar = document.createElement('div');
   infoBar.className = 'info-bar';
   
   const name = document.createElement('div');
   name.className = 'name';
   name.textContent = item.name;
   infoBar.appendChild(name);

   const res = document.createElement('div');
   res.className = 'resolution';
   if (item.width && item.height) {
     res.textContent = `${item.width} x ${item.height}`;
   }
   infoBar.appendChild(res);
   img.addEventListener('load', ()=>{
     if (!res.textContent) {
       res.textContent = `${img.naturalWidth} x ${img.naturalHeight}`;
     }
   });
   
   card.appendChild(img);
   card.appendChild(infoBar);

   // 删除模式：点击卡片任意区域切换选中，避免必须点到图片
   card.addEventListener('click', (e) => {
     if(currentMode !== 'delete') return;
     if(card.classList.contains('placeholder')) return;
     e.preventDefault();
     e.stopPropagation();
     toggleDelete(card, item.rel);
   });
   
   // 鼠标悬停事件，用于空格键预览
   card.addEventListener('mouseenter', () => {
     if(!card.classList.contains('placeholder')) {
       const img = card.querySelector('img.thumb');
       if(img) hoveredCardSrc = img.src;
     }
   });
   card.addEventListener('mouseleave', () => {
     hoveredCardSrc = null;
   });

   // 点击选中并移动图片或删除图片
   img.addEventListener('click', async (e) => {
     // 删除模式交给 card 处理，避免双触发
     if(currentMode === 'delete') { return; }
     
     // 非删除模式：若已选中则直接返回，避免重复操作
     if(card.classList.contains('selected')) return;
     
     card.classList.add('selected');
     img.classList.add('fadeout');
    
    try {
      const endpoint = '/select';
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({rel: item.rel})
      });
      
      if(res.ok) {
        // 操作成功后，保留占位避免布局抖动
        const prevHeight = card.getBoundingClientRect().height;
        card.style.height = prevHeight + 'px';
        card.style.minHeight = prevHeight + 'px';
        
        // 轻微延时以配合淡出动画
        setTimeout(() => {
          card.classList.add('fadeout');
          setTimeout(() => {
            // 将卡片转为占位元素
            card.classList.remove('selected');
            card.classList.remove('focus');
            card.classList.remove('fadeout');
            while(card.firstChild) card.removeChild(card.firstChild);
            card.classList.add('placeholder');
            const ph = document.createElement('div');
            ph.className = 'placeholder-inner';
            ph.textContent = '已移动';
            card.appendChild(ph);
          }, 220); // 与 CSS 过渡时长匹配
        }, 60);
        updateProgress();
      } else {
        const err = await res.json();
        alert(err.error || '移动失败');
        card.classList.remove('selected');
        img.classList.remove('fadeout');
      }
    } catch(e) {
      alert('网络错误');
      card.classList.remove('selected');
      img.classList.remove('fadeout');
    }
  });
  
  return card;
 }

// 更新进度显示
async function updateProgress() {
  try {
    const res = await fetch('/status');
    const data = await res.json();
    if(res.ok) {
      progress.textContent = `进度: ${data.position}/${data.total} (剩余 ${data.remaining})`;
      // 同步顶部信息：固定初始总数 + 当前剩余
      if(initialTotal != null){
        info.textContent = `共 ${initialTotal} 张图片（剩余 ${data.remaining} 张）`;
      }
    }
  } catch(e) {
    console.error('更新进度失败:', e);
  }
}

// 预览功能逻辑
const previewModal = document.getElementById('previewModal');
const previewImg = document.getElementById('previewImg');
const closePreviewBtn = document.getElementById('closePreviewBtn');

function openPreview(src) {
  // 替换为高清大图（移除缩略图参数）
  // 假设 /thumb 接口 path 参数可以直接复用，这里简单处理：如果是 /thumb?path=... 保持不变
  // 如果需要原图，当前 /thumb 其实就是返回原图，所以直接用 src 即可
  previewImg.src = src;
  previewImg.classList.remove('zoom');
  previewModal.style.display = 'flex';
}

function closePreview() {
  previewModal.style.display = 'none';
  previewImg.src = '';
}

closePreviewBtn.addEventListener('click', closePreview);

// 点击背景关闭
previewModal.addEventListener('click', (e) => {
  if (e.target === previewModal || e.target.id === 'previewContainer') {
    closePreview();
  }
});

// 点击图片切换 1:1 / 适应屏幕
previewImg.addEventListener('click', (e) => {
  e.stopPropagation(); // 防止触发背景关闭
  previewImg.classList.toggle('zoom');
  if(previewImg.classList.contains('zoom')){
    previewImg.style.cursor = 'zoom-out';
  } else {
    previewImg.style.cursor = 'zoom-in';
  }
});

// ESC 关闭预览
document.addEventListener('keydown', (e) => {
  if (e.key === 'Escape' && previewModal.style.display === 'flex') {
    closePreview();
  }
});

</script>
</body>
</html>
"""

# 工具函数

def is_image(path):
    ext = os.path.splitext(path)[1].lower()
    return ext in SUPPORTED_EXT


def scan_files(root):
    files = []
    for dirpath, _, filenames in os.walk(root):
        for fn in filenames:
            if is_image(fn):
                full = os.path.join(dirpath, fn)
                rel = os.path.relpath(full, root)
                files.append(rel)
    files.sort()
    return files


def processed_file_path():
    """
    记录文件统一放在程序目录下的 .do-image 中；
    为防止不同来源/目标组合互相覆盖，使用 (source|dest) 的 hash 作为文件名后缀。
    """
    src = state.get('source_dir', '')
    dst = state.get('dest_dir', '')
    key = f"{src}|{dst}".encode('utf-8', errors='ignore')
    h = hashlib.sha1(key).hexdigest()[:12]
    return os.path.join(RECORDS_DIR, f'processed_{h}.txt')


def thumb_cache_root():
    """
    将缩略图缓存目录从目标目录迁移到程序目录下，避免在目标目录生成 .thumbs。
    尽管当前 /thumb 已直接返回原图，不再使用缓存，这里保持函数兼容。
    """
    os.makedirs(THUMBS_DIR, exist_ok=True)
    return THUMBS_DIR


def thumb_cache_path(rel, ext_hint='jpg'):
    # 在缓存目录中复制目录层级，防止同名冲突
    root = thumb_cache_root()
    rel_norm = rel.replace('/', os.sep)
    path = os.path.join(root, rel_norm)
    base, _ = os.path.splitext(path)
    # 统一保存为 jpg 缩略图
    return base + f'.{ext_hint}'


@app.post('/init')
def init_route():
    data = request.get_json(force=True)
    source = data.get('source', '').strip()
    dest = data.get('dest', '').strip()
    mode = data.get('mode', 'select').strip() if isinstance(data.get('mode', 'select'), str) else 'select'

    if not source:
        return jsonify({'error': '请提供来源文件夹'}), 400
    if mode != 'delete' and not dest:
        return jsonify({'error': '请提供目标文件夹'}), 400
    if not os.path.isdir(source):
        return jsonify({'error': '来源文件夹不存在'}), 400

    # 非删除模式下，目标目录需要存在（或创建）
    if mode != 'delete' and dest:
        os.makedirs(dest, exist_ok=True)

    all_files = scan_files(source)

    # 读取历史 processed 列表（优先从新位置读取；删除模式允许空目标，不迁移旧位置）
    processed = set()

    # 先设置 state 以便 processed_file_path 使用最新 source/dest 计算
    state['source_dir'] = source
    state['dest_dir'] = dest

    pf_new = processed_file_path()
    if os.path.exists(pf_new):
        with open(pf_new, 'r', encoding='utf-8') as f:
            for line in f:
                val = line.strip()
                if val:
                    processed.add(val)

    # 仅当存在目标目录且为筛选模式时，兼容读取目标目录旧文件 .processed.txt
    if mode != 'delete' and dest:
        legacy_pf = os.path.join(dest, '.processed.txt')
        if os.path.exists(legacy_pf):
            with open(legacy_pf, 'r', encoding='utf-8') as f:
                for line in f:
                    val = line.strip()
                    if val:
                        processed.add(val)

    state['all_files'] = all_files
    state['processed'] = processed
    state['cursor'] = 0
    state['last_batch'] = []
    state['undo_stack'].clear()
    state['mode'] = mode

    # 将集合内容写回新位置，统一后续写入位置（不删除旧文件，避免意外）
    try:
        with open(pf_new, 'w', encoding='utf-8') as f:
            for rel in sorted(processed):
                f.write(rel + '\n')
    except Exception:
        pass

    return jsonify({'total': len(all_files)})


@app.get('/')
def home():
    return render_template_string(HTML)


def mark_last_batch_as_processed():
    if not state['last_batch']:
        return
    dst_root = state['dest_dir']
    processed_file = processed_file_path()
    to_add = []
    for rel in state['last_batch']:
        if rel not in state['processed']:
            state['processed'].add(rel)
            to_add.append(rel)
    if to_add:
        os.makedirs(dst_root, exist_ok=True)
        with open(processed_file, 'a', encoding='utf-8') as f:
            for rel in to_add:
                f.write(rel + '\n')
    state['last_batch'] = []


@app.get('/batch')
def batch():
    if not state['source_dir']:
        return jsonify({'error': '请先初始化来源和目标文件夹'}), 400
    try:
        size = int(request.args.get('size', '10'))
    except ValueError:
        size = 10

    mark_last_batch_as_processed()

    all_files = state['all_files']
    processed = state['processed']

    items = []
    i = state['cursor']
    n = len(all_files)
    while i < n and len(items) < size:
        rel = all_files[i]
        if rel not in processed:
            items.append(rel)
        i += 1
    state['cursor'] = i
    state['last_batch'] = items.copy()

    total = len(all_files)
    unseen = sum(1 for f in all_files if f not in processed)
    remaining = max(0, unseen - len(items))
    position = total - remaining

    payload_items = [{'rel': f, 'name': os.path.basename(f)} for f in items]
    return jsonify({
        'items': payload_items,
        'position': position,
        'total': total,
        'remaining': remaining
    })


@app.get('/thumb')
def thumb():
    rel = request.args.get('path', '')
    mode = request.args.get('mode', 'select')
    if not rel:
        return 'missing', 400
    
    # 根据模式选择目录
    if mode == 'delete':
        root_dir = state['source_dir']  # 删除模式使用来源目录
    else:
        root_dir = state['source_dir']  # 筛选模式使用源目录
    
    full = os.path.join(root_dir, rel)
    if not os.path.isfile(full):
        return 'not found', 404

    # 直接返回原图，不进行任何压缩
    directory = os.path.dirname(full)
    filename = os.path.basename(full)
    return send_from_directory(directory, filename)


@app.post('/select')
def select_item():
    data = request.get_json(force=True)
    rel = data.get('rel')
    if not rel:
        return jsonify({'error': '缺少参数'}), 400

    src_root = state['source_dir']
    dst_root = state['dest_dir']

    src_path = os.path.join(src_root, rel)
    dst_path = os.path.join(dst_root, rel)

    if not os.path.exists(src_path):
        state['processed'].add(rel)
        processed_file = processed_file_path()
        with open(processed_file, 'a', encoding='utf-8') as f:
            f.write(rel + '\n')
        return jsonify({'ok': True})

    os.makedirs(os.path.dirname(dst_path), exist_ok=True)

    try:
        os.replace(src_path, dst_path)
    except Exception as e:
        return jsonify({'error': str(e)}), 500

    processed_file = processed_file_path()
    if rel not in state['processed']:
        state['processed'].add(rel)
        with open(processed_file, 'a', encoding='utf-8') as f:
            f.write(rel + '\n')

    # 记录撤销栈
    state['undo_stack'].append(rel)
    if len(state['undo_stack']) > 200:
        state['undo_stack'] = state['undo_stack'][-200:]

    return jsonify({'ok': True})


def remove_from_processed(rel):
    if rel in state['processed']:
        state['processed'].remove(rel)
    pf = processed_file_path()
    if os.path.exists(pf):
        try:
            with open(pf, 'r', encoding='utf-8') as f:
                lines = [ln.rstrip('\n') for ln in f]
            lines = [ln for ln in lines if ln != rel]
            with open(pf, 'w', encoding='utf-8') as f:
                for ln in lines:
                    f.write(ln + '\n')
        except Exception:
            pass


@app.post('/undo_last')
def undo_last():
    if not state['undo_stack']:
        return jsonify({'error': '没有可撤销的操作'}), 400
    rel = state['undo_stack'].pop()
    src_root = state['source_dir']
    dst_root = state['dest_dir']
    src_path = os.path.join(src_root, rel)
    dst_path = os.path.join(dst_root, rel)

    # 将文件从目标移回来源
    if os.path.exists(dst_path):
        os.makedirs(os.path.dirname(src_path), exist_ok=True)
        try:
            os.replace(dst_path, src_path)
        except Exception as e:
            # 回退失败则把栈元素放回
            state['undo_stack'].append(rel)
            return jsonify({'error': str(e)}), 500
    # 从 processed 移除，使其重新参与筛选
    remove_from_processed(rel)

    return jsonify({'ok': True, 'item': {'rel': rel, 'name': os.path.basename(rel)}})


@app.post('/delete')
def delete_file():
    """删除文件接口，同时删除图片和同名txt文件"""
    data = request.get_json(force=True)
    rel = data.get('rel')
    if not rel:
        return jsonify({'error': '缺少参数'}), 400

    # 删除模式下应该删除来源目录的文件
    src_root = state['source_dir']
    src_path = os.path.join(src_root, rel)
    
    try:
        # 检查文件是否存在
        if not os.path.exists(src_path):
            # 文件不存在，直接返回成功（可能已被删除）
            print(f"[删除] 文件不存在(来源): {src_path}")
            return jsonify({'ok': True})
        
        # 获取文件名（不含扩展名）
        file_dir = os.path.dirname(src_path)
        file_name_without_ext = os.path.splitext(os.path.basename(src_path))[0]
        
        # 删除图片文件（来源目录）
        print(f"[删除] 正在删除文件(来源): {src_path}")
        os.remove(src_path)
        print(f"[删除] 文件删除成功(来源): {src_path}")
        
        # 查找并删除同名txt文件（来源目录）
        txt_file_path = os.path.join(file_dir, file_name_without_ext + '.txt')
        if os.path.exists(txt_file_path):
            print(f"[删除] 正在删除txt文件(来源): {txt_file_path}")
            os.remove(txt_file_path)
            print(f"[删除] txt文件删除成功(来源): {txt_file_path}")
        
        # 标记为已处理
        processed_file = processed_file_path()
        if rel not in state['processed']:
            state['processed'].add(rel)
            with open(processed_file, 'a', encoding='utf-8') as f:
                f.write(rel + '\n')
        
        return jsonify({'ok': True})
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.get('/status')
def status():
    mode = state.get('mode', 'select')
    processed = state['processed']
    if mode == 'delete':
        src_root = state['source_dir']
        unseen_list = scan_files(src_root)
        start = state.get('page_start', 0)
        # 当前页仍存在的项目数量（基于实际文件存在）
        current_batch_existing = [
            f for f in state.get('last_batch', [])
            if os.path.exists(os.path.join(src_root, f))
        ]
        remaining = len(unseen_list) - start - len(current_batch_existing)
        if remaining < 0:
            remaining = 0
        total = len(unseen_list)
        position = min(start, len(unseen_list))
        return jsonify({'total': total, 'position': position, 'remaining': remaining})
    else:
        all_files = state['all_files']
        unseen_list = [f for f in all_files if f not in processed]
        start = state.get('page_start', 0)
        current_batch_unprocessed = [f for f in state.get('last_batch', []) if f not in processed]
        remaining = len(unseen_list) - start - len(current_batch_unprocessed)
        if remaining < 0:
            remaining = 0
        total = len(all_files)
        position = len(processed) + min(start, len(unseen_list))
        return jsonify({'total': total, 'position': position, 'remaining': remaining})


@app.get('/list_dir')
def list_dir_api():
    # 列出 Windows 驱动器或指定目录的子目录
    path = request.args.get('path', '')
    result = {
        'path': '',
        'entries': [],
        'parent': None,
        'drives': []
    }
    # 获取驱动器列表
    drives = []
    for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ':
        drive = f"{c}:\\"
        if os.path.exists(drive):
            drives.append(drive)
    result['drives'] = drives

    if not path:
        return jsonify(result)

    norm = os.path.normpath(path)
    # 规范成带反斜杠的盘符根路径
    if len(norm) == 2 and norm[1] == ':':
        norm = norm + '\\'
    result['path'] = norm

    # 计算父级
    parent = os.path.dirname(norm.rstrip('\\'))
    if parent and parent != norm.rstrip('\\'):
        if len(parent) == 2 and parent[1] == ':':
            parent = parent + '\\'
        result['parent'] = parent

    # 列出子目录
    try:
        with os.scandir(norm) as it:
            dirs = []
            for entry in it:
                if entry.is_dir():
                    dirs.append({'name': entry.name, 'path': os.path.join(norm, entry.name), 'type': 'dir'})
        dirs.sort(key=lambda x: x['name'].lower())
        result['entries'] = dirs
    except Exception as e:
        return jsonify({'error': str(e), **result}), 400

    return jsonify(result)


# 新增分页接口：根据未处理文件列表进行分页（page 从 0 开始）
@app.get('/batch_page')
def batch_page():
    if not state['source_dir']:
        return jsonify({'error': '请先初始化来源和目标文件夹'}), 400
    try:
        size = int(request.args.get('size', '10'))
    except ValueError:
        size = 10
    try:
        page = int(request.args.get('page', '0'))
    except ValueError:
        page = 0

    size = max(1, min(200, size))
    page = max(0, page)
    
    # 检查是否为删除模式
    mode = request.args.get('mode', 'select')
    # 排序参数：sort=name|time, order=asc|desc；也兼容 sort=name_asc 等组合值
    sort_param = (request.args.get('sort') or '').strip().lower()
    order_param = (request.args.get('order') or '').strip().lower()
    sort_key = 'name'
    sort_order = 'asc'
    if sort_param in ('name', 'time', 'mtime', 'ctime'):
        sort_key = 'time' if sort_param in ('time', 'mtime', 'ctime') else 'name'
        sort_order = 'asc' if order_param != 'desc' else 'desc'
    elif sort_param in ('name_asc', 'name_desc', 'time_asc', 'time_desc', 'mtime_asc', 'mtime_desc', 'ctime_asc', 'ctime_desc'):
        if 'name' in sort_param:
            sort_key = 'name'
        else:
            sort_key = 'time'
        sort_order = 'desc' if sort_param.endswith('desc') else 'asc'
    
    if mode == 'delete':
        # 删除模式：显示来源目录的文件
        target_dir = state['source_dir']
        if not os.path.isdir(target_dir):
            return jsonify({'error': '来源文件夹不存在'}), 400
        all_files = scan_files(target_dir)
        # 删除模式下不需要processed过滤，显示所有文件（来源目录中存在的）
        unseen_list = all_files
    else:
        # 筛选模式：显示源目录的未处理文件
        all_files = state['all_files']
        processed = state['processed']
        unseen_list = [rel for rel in all_files if rel not in processed]

    # 排序实现
    def sort_key_func(rel):
        if sort_key == 'name':
            return os.path.basename(rel).lower()
        else:
            # 按文件时间排序（优先使用修改时间）
            root_dir = state['source_dir']
            full = os.path.join(root_dir, rel)
            try:
                return os.path.getmtime(full)
            except Exception:
                return 0.0
    try:
        unseen_list.sort(key=sort_key_func, reverse=(sort_order == 'desc'))
    except Exception:
        pass

    start = page * size
    end = start + size
    page_items = unseen_list[start:end]

    # 记录当前页面起始位置，供 /status 计算
    state['page_start'] = start
    # 更新 last_batch 以便 /status 正确反映当前页进度
    state['last_batch'] = page_items.copy()

    total = len(all_files)
    if mode == 'delete':
        processed_count = 0
        remaining = len(unseen_list) - start - len(page_items)
        position = start
    else:
        processed = state['processed']
        processed_count = len(processed)
        remaining = len(unseen_list) - start - len(page_items)
        position = processed_count + start
    
    # 确保进度计算正确
    if remaining < 0:
        remaining = 0

    payload_items = []
    for f in page_items:
        item = {'rel': f, 'name': os.path.basename(f)}
        if PIL_AVAILABLE:
            try:
                # 获取图片完整路径（始终在源目录读取分辨率）
                src_root = state['source_dir']
                full_path = os.path.join(src_root, f)
                with Image.open(full_path) as img:
                    item['width'], item['height'] = img.size
            except Exception:
                pass
        payload_items.append(item)

    return jsonify({
        'items': payload_items,
        'position': position,
        'total': total,
        'remaining': remaining
    })

if __name__ == '__main__':
    port = int(os.environ.get('PORT', '5173'))
    app.run(host='0.0.0.0', port=port, debug=True)
