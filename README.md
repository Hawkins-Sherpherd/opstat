# 运营数据报表

## 环境需求
- Python 3.14 或更高
  - 理论上可在更低版本上运行，但本项目在编写时使用 Python 3.14.2
  - 本项目使用的 tomllib 库在 Python 3.11 版本引入

## 如何运行

### 创建虚拟环境并切换到虚拟环境

- **Windows (PowerShell)**

```powershell
python -m venv .venv
# 激活虚拟环境
.\.venv\Scripts\Activate.ps1
# 如果因执行策略被阻止，可用：
# Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
```

- **Windows (CMD)**

```cmd
python -m venv .venv
.\.venv\Scripts\activate.bat
```

- **macOS / Linux (bash/zsh)**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 安装依赖
```
pip -r requirements.txt
```

### 生成数据
在生成数据前，检查 config.preprocess.toml 的内容，默认情况下生成的数据来自于项目目录下的示例数据。
```
python preprocess.py
```

### 运行
```
python serve.py
```