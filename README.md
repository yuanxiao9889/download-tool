# 图片筛选服务器（跨平台一键启动）

本项目提供一个浏览器端的本地图片筛选工具，支持“筛选移动”和“删除”两种模式，适合在大量图片中快速挑选或清理。

## 环境要求

- Windows 10/11 / Linux / macOS
- 安装了 Python（建议 3.10+）。Windows 多数机器自带 `py` 启动器；如未安装请从官网安装。
- 无需手动创建虚拟环境，启动脚本会自动完成。

## 快速开始（推荐）

- Windows：双击运行根目录的 `start.bat`。
- Linux/macOS：赋予权限后运行 `./start.sh`（或 `bash start.sh`）。
- 脚本将自动：
  - 检测本机是否有 `py` 或 `python`
  - 创建虚拟环境到 `./.venv`
  - 安装依赖 `Flask==3.0.0`
  - 启动服务并在浏览器打开 `http://127.0.0.1:5173/`（如端口占用自动切换）

> 如首次启动耗时稍长属正常（下载依赖）。后续将直接启动。

## 备用：PowerShell 启动（Windows）

部分机器的 PowerShell 默认禁止运行脚本。可以使用“绕过策略”的方式运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1 -Port 5173
```

`start.ps1` 会自动创建虚拟环境并安装依赖，然后启动服务。

## 备用：手动安装与启动

```powershell
py -m venv .venv
.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
$env:PORT="5173"
.\\.venv\\Scripts\\python.exe app.py
```

### 备用：Linux/macOS 手动启动
```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
PORT=5173 python app.py
```

## 使用说明

- 打开页面后，填写“来源文件夹”和“目标文件夹”（删除模式下目标可留空）。
- 选择“每批数量”与“模式”：
  - 筛选模式：点击图片即“选中并移动”到目标目录
  - 删除模式：点击卡片切换选中；按删除按钮或键盘 `Del` 删除选中图片及同名 `.txt`
- 点击“应用”加载数据。之后可以翻页与操作。

### 键盘快捷键

- `N` 或 `→`：下一页
- `←`：上一页
- `Space` / `Enter`：选中当前高亮图片（删除模式下为切换选中）
- `Z`：撤销上一次移动（仅筛选模式）
- `Del`：删除模式下删除选中项（若未选中，将尝试对当前高亮项先选中并立即删除）

### 断点续读与进度

- 会话状态（来源/目标/模式/页码/批量大小）存储在浏览器本地。
- 顶部显示初始总数与当前剩余；底部显示当前进度。

## 数据存储位置

- 处理记录文件会写入程序目录下 `./.do-image/processed_*.txt`，文件名包含 `source|dest` 的哈希以区分不同组合。
- 缩略图缓存目录保留为 `./.do-image/thumbs`（当前缩略图直接返回原图）。

## 常见问题

- PowerShell 报“禁止运行脚本”：使用批处理 `启动服务器.bat` 或上面“绕过策略”的命令。
- 提示“未检测到 Python”：请先安装 Python（Windows 推荐使用官方安装包，安装时勾选“Add Python to PATH”，或确保安装了 `py` 启动器）。
- 端口被占用：修改批处理中的 `PORT` 变量，或用 `start.ps1 -Port 8000`。
- 无法移动/删除：检查来源与目标路径的读写权限；管理员权限或磁盘挂载问题可能导致失败。
- 页面空白或无图片：确认来源目录可访问且包含受支持的图片格式（`jpg/jpeg/png/gif/bmp/webp`）。

## 进阶配置

- 端口：后端读取环境变量 `PORT`（默认 `5173`），见 `app.py`。
- 浏览器自动打开：批处理脚本会在启动时自动打开浏览器，可按需移除。

## 跨机器兼容建议

- Windows：优先使用 `start.bat` 或 PowerShell。
- Linux / macOS：优先使用 `start.sh`。目录选择器的驱动器列表（`/list_dir`）面向 Windows；在非 Windows 系统上请直接在页面填写绝对路径并点击“应用”，功能正常可用。

## 目录结构

```
do-image/
├── app.py                # 后端与前端合一的应用入口
├── requirements.txt      # 依赖（Flask）
├── start.bat             # Windows 一键安装与启动（调用 PowerShell）
├── start.ps1             # PowerShell 启动脚本（支持自动安装与端口检测）
├── start.sh              # Linux/macOS 一键安装与启动（端口检测）
└── .do-image/            # 处理记录与缩略图缓存目录
```

## 分发为独立可执行文件（Windows）

如果希望在没有 Python 的电脑上使用，可在本机运行打包：

1. 安装开发依赖：`.\.venv\Scripts\python.exe -m pip install pyinstaller`
2. 打包：`pyinstaller -F app.py`
3. 在 `dist` 目录获得 `app.exe`，运行前设置端口例如：
   ```bat
   set PORT=5173
   app.exe
   ```

## 关键接口位置

- 初始化：`app.py:845` `/init`
- 分页：`app.py:1190` `/batch_page`
- 缩略图：`app.py:969` `/thumb`
- 选择移动：`app.py:992` `/select`
- 撤销：`app.py:1049` `/undo_last`
- 删除：`app.py:1074` `/delete`
- 状态：`app.py:1122` `/status`
- 目录选择器：`app.py:1140` `/list_dir`
- 启动入口：`app.py:1255`（读取 `PORT` 并启动）

## 许可

本地工具，按你自己的用途自由使用。
