# ScholarRAG-Agent

Cross-language, evidence-grounded question answering for research papers. This project extends [rag-bot-fastapi](https://github.com/Zlash65/rag-bot-fastapi) under its MIT license. The public source is based on local revision d7104739.

See [User Guide](USER_GUIDE.md), [Cross-Language Evaluation](CROSS_LANGUAGE_EVALUATION.md), and [QASPER attribution](evaluation/DATA_ATTRIBUTION.md). Upstream documentation follows below.

> 当前版本0.5.2：本地跨语言检索、实测结果与限制见 [交付报告](V052_DELIVERY_REPORT.md)、[评测报告](CROSS_LANGUAGE_EVALUATION.md)。下文旧版本报告保留作为历史记录。

<!-- V050-QUALITY -->
> 当前版本0.5.0：质量修复及真实/合成验证边界见 [V050_DELIVERY_REPORT.md](V050_DELIVERY_REPORT.md)。0.4.0测试和报告保留为历史记录。

<!-- SCHOLAR-DELIVERY -->
> 2026-11-05：当前已升级至 ScholarRAG-Agent 0.4.0。请先阅读 [使用指南](USER_GUIDE.md)、[功能验收矩阵](FEATURE_MATRIX.md)、[测试报告](TEST_REPORT.md) 与 [评测报告](EVALUATION_REPORT.md)。以下历史说明保留供参考。

# 👽 RAG PDFBot - V3 (FastAPI + Streamlit)

## 当前本地版本：研证 · 论文证据工作台

已增加知识库与文档版本管理、指定论文聊天、中文连续追问、按篇均衡的论文对照、研究设计拆解、来源页码预览、账号/知识库授权、后台任务及备份恢复。
使用方法见 [中文指南](LOCAL_SETUP_GUIDE.md)，实际实现、特色与测试边界见 [升级报告](RESEARCH_UPGRADE_REPORT.md)。
当前是通过本机功能验收的单实例企业化基础版；正式企业上线仍需组织接入、安全、负载和真实业务数据验收。下方保留原开源项目说明。

> Windows 本地部署、DeepSeek 配置和 PyCharm 一键启动请先阅读 [中文指南](LOCAL_SETUP_GUIDE.md) 与 [实际部署报告](DEPLOYMENT_REPORT.md)。依赖已固定版本，使用项目 `.venv`；密钥仅填写根目录 `.env`，不要写进源码。下方保留原仓库介绍与历史示例。

This is the **production-ready refactor** of [rag-bot-chroma](https://github.com/Zlash65/rag-bot-chroma), introducing a real separation between frontend (UI) and backend (logic) using **Streamlit** and **FastAPI** respectively. This modular architecture helps in scaling, extending, and deploying the bot in real-world environments.

---

<details>
  <summary> 🔗 Helpful Links </summary>

- 🧑‍💻 [Version 1 - Basic RAG PDFBot (FAISS)](https://github.com/Zlash65/rag-bot-basic)
- ✍️ [V1 Blog Walkthrough](https://dev.to/zlash65/building-a-rag-powered-pdf-chatbot-with-langchain-streamlit-and-faiss-9i9)

- 🧑‍💻 [Version 2 - Modular Streamlit + Chroma](https://github.com/Zlash65/rag-bot-chroma)
- ✍️ [V2 Blog Walkthrough](https://dev.to/zlash65/refactoring-rag-pdfbot-modular-design-with-langchain-streamlit-and-chromadb-41fn)

- 🧑‍💻 [Version 3 - Streamlit + FastAPI](https://github.com/Zlash65/rag-bot-fastapi)
- ✍️ [V3 Blog Walkthrough](https://dev.to/zlash65/rag-pdfbot-v3-from-prototype-to-production-ready-ish-58h7)

</details>

---

## 🔄 What Changed from `rag-bot-chroma`

| Feature | Version 2 | Version 3 |
|--------|-------------|--------------|
| Codebase | One Streamlit app | Split into `client/` + `server/` |
| PDF Upload | In Streamlit | Async FastAPI API |
| Chat | In Streamlit | Calls `/chat` API |
| Vectorstore | In UI | Controlled by backend |
| Model Options | Static | Dynamically fetched |
| Inspector | In sidebar | Main panel toggle |
| Splitting | `RecursiveTextSplitter` | `TokenTextSplitter` |
| UX | Crude | Responsive, clear, downloadable |
| Extendability | Hard | Easy to plug new LLMs, tools |

---

## 🧪 How It Looks

### Demo
![demo-gif](/assets/rag-bot-fastapi.gif)

---

## 🏗️ Architecture

![architecture](/assets/rag-bot-fastapi-architecture.png)

---

## 🚀 Features

- 📁 Upload multiple PDFs and chat with them
- 🔌 Choose from Groq or Gemini as LLM providers
- 🔎 Query inspector for vectorstore transparency
- 🧠 RAG with LangChain + ChromaDB
- 📦 Streamlit frontend, FastAPI backend
- 🧪 Token-based chunking for LLM precision
- 💬 Downloadable chat history
- 🧰 Tools for reset, undo, clear
- 🌐 Fully API-driven interaction

---

<details>
  <summary>🛠️ Tech Stack</summary>

- **Frontend**: Streamlit
- **Backend**: FastAPI
- **LLMs**: Groq & Gemini via LangChain
- **Vector DB**: ChromaDB
- **Embeddings**: HuggingFace & Google GenAI
- **Chunking**: TokenTextSplitter (was RecursiveCharacterTextSplitter)
- **Parsing**: PyPDF
- **Orchestration**: LangChain Retrieval Chain

</details>

---

## 📦 Installation

```bash
git clone https://github.com/Zlash65/rag-bot-fastapi.git
cd rag-bot-fastapi
```

Setup Virtual Environment:
```bash
python3 -m venv venv
source venv/bin/activate
```

Install frontend:

```bash
cd client
pip3 install -r requirements.txt
```

Install backend:

```bash
cd ../server
pip3 install -r requirements.txt
```

---

## 🔐 API Keys Required

- **Groq API key** from [console.groq.com](https://console.groq.com/)
- **Google Gemini API key** from [ai.google.dev](https://ai.google.dev/)

Create a `.env` file:

```env
GROQ_API_KEY=your-groq-key
GOOGLE_API_KEY=your-google-key
```

---

## ▶️ Run the Bot

Start FastAPI backend:

```bash
# Terminal 1
cd server
uvicorn main:app --reload
```

Start Streamlit frontend:

```bash
# Terminal 2
cd client
streamlit run app.py
```

---

<details>
  <summary>📁 Project Structure</summary>

```bash
rag-bot-v3/
├── client/                         # Streamlit Frontend
│   ├── app.py                      # Main Streamlit entrypoint
│   ├── components/                 # UI modules
│   │   ├── chat.py
│   │   ├── inspector.py
│   │   └── sidebar.py
│   ├── state/
│   │   └── session.py              # Session state manager
│   ├── utils/
│   │   ├── api.py                  # Talks to backend
│   │   ├── config.py               # API_URL and config values
│   │   └── helpers.py              # API wrappers for frontend
│   ├── requirements.txt
│   └── README.md

├── server/                         # FastAPI Backend
│   ├── api/
│   │   ├── routes.py               # API endpoints
│   │   └── schemas.py              # Pydantic schemas for I/O
│   ├── core/
│   │   ├── document_processor.py   # Handles PDF validation and chunking
│   │   ├── llm_chain_factory.py    # Builds LLM chains and prompts
│   │   └── vector_database.py      # Embeddings + ChromaDB ops
│   ├── config/
│   │   └── settings.py             # App config, model provider setup
│   ├── utils/
│   │   └── logger.py               # Logging setup
│   ├── main.py                     # FastAPI app entrypoint
│   ├── requirements.txt
│   └── README.md

├── README.md                       # Root README (overview + instructions)
├── .gitignore
```

</details>

---

<details>
  <summary> 👓 Different Views </summary>

| View | Description |
|------|-------------|
| 💬 Chat | Renders chat bubbles, input box, and chat history download |
| 🔬 Inspector | Renders inspector to test vectorstore responses |

![views](/assets/rag-bot-fastapi-clean-ui-ux.gif)

</details>

---

<details>
  <summary>🧼 Tools Panel</summary>

| Button | Function |
|----------|--------|
| 🔄 Reset | Clears session state and reruns app |
| 🧹 Clear Chat | Clears chat + PDF submission |
| ↩️ Undo | Removes last question/response |

</details>

---

<details>
  <summary>📦 Download Chat History</summary>

Chat history is saved in the session state and can be exported as a CSV with the following columns:

| Question | Answer | Model Provider | Model Name | PDF File | Timestamp |
|----------|--------|----------------|------------|---------------------|-----------|
| What is this PDF about? | This PDF explains... | Groq | llama3-70b-8192 | file1.pdf, file2.pdf | 2025-07-03 21:00:00 |

</details>

---

<details>
  <summary>🙏 Acknowledgements</summary>

- [LangChain](https://www.langchain.com/)
- [Streamlit](https://streamlit.io/)
- [Groq](https://console.groq.com/)
- [Google Gemini](https://ai.google.dev/)
- [Chroma](https://docs.trychroma.com/)

</details>

---

## 🧠 New to this Project?

Start from the basics:
👉 [Version 1 - rag-bot-basic](https://github.com/Zlash65/rag-bot-basic)

Understand modular design:
👉 [Version 2 - rag-bot-chroma](https://github.com/Zlash65/rag-bot-chroma)

Then return here for real-world patterns.

---

Happy building! 🛠️
