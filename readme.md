# 1) 安装基础环境
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nodejs npm

# 2) 上传项目后进入目录
cd /path/to/project

# 3) 虚拟环境
python3 -m venv .venv
source .venv/bin/activate

# 4) 安装 Python 依赖
pip install -r requirements.txt

# 5) 当前部署方案不启用 Chromium（use_browser=false）
# 无需安装 Playwright 浏览器，直接运行脚本即可