# 纯小白手把手教程：本地运行 → 上传 GitHub → 免费上线

按照下面 3 大步操作，就能让你的项目变成一个**点开链接就能体验的在线作品集**，直接写进简历！

---

## 第一步：在自己电脑上跑起来

1. 打开终端（Windows 按 `Win + R`，输入 `cmd` 回车；或者在项目文件夹地址栏输入 `cmd` 回车）。
2. 进入项目文件夹：
   ```bash
   cd C:\Users\30516\.gemini\antigravity\scratch\bank-rm-credit-demo
   ```
3. 安装项目需要的 3 个 Python 工具包（加上国内镜像速度更快）：
   ```bash
   pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
   ```
4. 启动程序：
   ```bash
   streamlit run app.py
   ```
5. 等几秒钟，浏览器会自动弹出你的银行工作台网页！
   - 提示：想停止运行，在命令行窗口按 `Ctrl + C` 即可。

---

## 第二步：上传到你的 GitHub

### 方法 A：网页直接拖拽（零命令行，最简单！）
1. 登录 [GitHub](https://github.com)，点击右上角 **`+` → `New repository`**。
2. 仓库名称填：`bank-rm-credit-demo`（保持 **Public** 公开，这样 HR 才能看到）。
3. 点击 **Create repository** 创建空仓库。
4. 在新页面点击 **`uploading an existing file`**。
5. 打开你的项目文件夹，把以下内容全部拖进网页（**不要**上传 `__pycache__` 文件夹）：
   - `app.py`
   - `faq_kb.json`
   - `requirements.txt`
   - `README.md`
   - `.gitignore`
   - `data/` 文件夹
   - `src/` 文件夹
   - `docs/` 文件夹
6. 在页面下方写一句 `feat: initial commit of bank RM demo`，点击 **`Commit changes`** 完成上传！

> 小技巧：上传后记得把项目跑起来的 3 张漂亮截图保存进 `docs/` 文件夹，再贴到 `README.md` 里，简历加分效果直接翻倍！

---

## 第三步：免费部署一个公网体验链接（Streamlit Cloud）

1. 打开 [Streamlit Community Cloud](https://share.streamlit.io/)，用你的 **GitHub 账号登录**。
2. 点击 **`Create app`** → 选择 **`Yup, I have an app`**。
3. 依次选择：
   - **Repository**：`你的用户名/bank-rm-credit-demo`
   - **Branch**：`main`
   - **Main file path**：`app.py`
4. 点击 **`Deploy!`**，等 1–2 分钟即可得到一个专属公网链接（例如 `https://xxx.streamlit.app`）。
5. 把这个在线链接粘贴到：
   - GitHub 的 `README.md` 最上方；
   - 你的求职简历项目经历栏里！

---

## 第四步：面试官可能会问你的 3 个业务问题（提前准备好）

1. **为什么不用复杂的机器学习模型，而用规则评分卡？**
   > 回答思路：银行零售信贷初筛非常强调**可解释性和合规性**，规则评分卡能让客户经理清楚看到“为什么扣分、怎么引导客户改善”，也便于向客户沟通解释；后续如果有真实合规数据集，再引入逻辑回归/决策树做对比验证。
2. **你加了本行资产（AUM）这个维度，是怎么考虑的？**
   > 回答思路：银行客户经理不只看单一贷款风险，也关注客户综合贡献和交叉营销机会（代发工资、存款、理财沉淀），这样既能优化客户分层，也能提升客户长期粘性。
3. **智能客服遇到“投诉”“诈骗”为什么要直接转人工？**
   > 回答思路：银行属于强监管行业，消费者权益保护（消保）和防诈合规是底线。敏感问题如果由自动程序随意作答，容易引发合规风险和客户不满，因此设计了关键词预警和优先升级人工机制。
