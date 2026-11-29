import json
import hashlib
from pathlib import Path
from uuid import uuid4
from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
from utils.research_api import ResearchAPI
from utils.api import get_supported_llm, get_supported_models

MODES = {'qa': '论文问答', 'methods': '研究设计拆解', 'compare': '多篇对照', 'review': '综述草稿', 'vision': '图表解读'}
NAVIGATION = ['科研Agent', '图表库与检索', '证据矩阵', '阅读与问答', '综述写作', '图表解读', '文档库', '历史会话', '评测与交付', '成员与审计']
STATUS = {'queued': '排队中', 'processing': '处理中', 'ready': '可阅读', 'error': '入库失败', 'deleted': '回收站', 'superseded': '历史版本'}


def preserve_legacy_uploads():
    """Preserve only PDFs already uploaded in this browser's old app session."""
    if st.session_state.get('research_legacy_saved') or not st.session_state.get('pdf_files'):
        return
    folder = Path(__file__).resolve().parents[2] / 'data' / 'legacy-upload-recovery' / uuid4().hex
    manifest = []
    for file in st.session_state.pdf_files:
        data = getattr(file, 'data', None)
        if isinstance(data, bytes) and b'%PDF-' in data[:1024]:
            folder.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256(data).hexdigest()
            (folder / (digest + '.pdf')).write_bytes(data)
            manifest.append({'filename': file.name, 'sha256': digest})
    if manifest:
        (folder / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    st.session_state.research_legacy_saved = True


def sources_view(api, sources, prefix):
    if not sources:
        return
    with st.expander(f'核对证据 · {len(sources)} 个片段'):
        st.caption('页码是 PDF 物理页码。标号有效不等于结论一定正确，请核对原文。')
        for i, source in enumerate(sources):
            st.text(f"[{source['source_id']}] {source['filename']} · v{source['version']} · 第 {source['page']} 页" + (' · 已引用' if source.get('cited') else ' · 候选证据'))
            st.code(source['text'], language=None, wrap_lines=True)
            if source.get('evidence_id'):
                st.caption(source['evidence_id']+' · 定位状态：'+source.get('location_status','unknown'))
                if st.button('核对证据来源状态',key=f'{prefix}-verify-{i}'):
                    st.json(api.get('/scholar/evidence/'+source['evidence_id']))
            if source.get('figure_id') and st.button('查看引用图表区域',key=f'{prefix}-figure-{i}'):
                st.image(api.get('/scholar/figures/'+source['figure_id']+'/image',binary=True))
            if st.button('查看原文页面', key=f'{prefix}-page-{i}'):
                st.image(api.get(f"/documents/{source['doc_id']}/pages/{source['page']}", binary=True), caption=f"PDF 第 {source['page']} 页")


def receipt_view(receipt):
    if not receipt:
        return
    with st.expander('查看本次检索与引用覆盖', expanded=False):
        if receipt.get('intent') == 'product_help':
            st.info(receipt['note'])
            return
        cols = st.columns(3)
        cols[0].metric('取回片段', receipt.get('evidence_count', 0))
        cols[1].metric('有效引用标号', receipt.get('valid_citations', 0))
        cols[2].metric('耗时（秒）', receipt.get('latency_seconds', 0))
        if receipt.get('scope'):
            st.dataframe([{'论文': r['filename'], '取回片段': r['retrieved_chunks'], '已引用片段': r['cited_chunks']} for r in receipt['scope']], hide_index=True, width='stretch')
        st.caption(receipt.get('note', ''))
        for warning in receipt.get('warnings', []): st.warning(warning)
        st.text('独立问题：' + receipt.get('question', ''))
        st.text('检索改写：' + receipt.get('retrieval_query', ''))
        st.caption(receipt.get('strategy', ''))


def markdown_export(turns):
    parts = []
    for turn in turns:
        parts.extend(['## ' + turn['question'], turn['answer'], '### 原文证据索引'])
        for source in turn.get('sources', []):
            parts.append(f"- [{source['source_id']}] {source['filename']} · v{source['version']} · PDF 第 {source['page']} 页")
    return '\n\n'.join(parts)


def show_turns(api):
    for i, turn in enumerate(st.session_state.research_turns):
        with st.chat_message('user'): st.text(turn['question'])
        with st.chat_message('assistant'):
            st.markdown(turn['answer'])
            sources_view(api, turn.get('sources', []), f'turn-{i}')
            receipt_view(turn.get('receipt'))
    if st.session_state.research_turns:
        left, right = st.columns(2)
        left.download_button('下载正文与引用 · Markdown', markdown_export(st.session_state.research_turns), 'research-draft.md', 'text/markdown')
        right.download_button('下载完整证据记录 · JSON', json.dumps(st.session_state.research_turns, ensure_ascii=False, indent=2), 'research-evidence.json', 'application/json')


def reading(api, kb_id, docs, provider, model, review=False):
    ready = {d['id']: d for d in docs if d['status'] == 'ready'}
    st.subheader('综述写作' if review else '阅读与问答')
    st.caption('基于你选择的文献生成叙述性综述草稿，保留逐篇证据矩阵和引用；不等同于系统综述。' if review else '先确认论文范围和任务，再在页面底部输入问题。上传文件请进入左侧“文档库”。')
    st.markdown('**1 · 选择本次使用的论文**')
    scope_kind = st.radio('阅读范围', ['全部就绪论文', '指定论文'], horizontal=True, key='research_scope_kind')
    selected = st.multiselect('勾选本次允许检索的论文', list(ready),
        format_func=lambda key: f"{ready[key]['filename']} · v{ready[key]['version']}", max_selections=20, key='research_selected_docs') if scope_kind == '指定论文' else list(ready)
    requested_scope = selected if scope_kind == '指定论文' else None
    st.markdown('**2 · 确认研究任务**')
    if st.session_state.get('research_mode') not in {'qa', 'methods', 'compare'}: st.session_state.research_mode = 'qa'
    mode = 'review' if review else st.selectbox('要完成什么任务？', ['qa', 'methods', 'compare'], format_func=MODES.get, key='research_mode')
    signature = (kb_id, tuple(sorted(selected)), mode)
    if st.session_state.research_scope != signature:
        st.session_state.update(research_scope=signature, research_conversation=None, research_turns=[], research_receipt=None)
    st.info(f"当前任务：{MODES[mode]} ｜ 已纳入 {len(selected)} 篇论文 ｜ 仅使用当前范围的证据")
    with st.expander('查看本次论文清单与会话规则'):
        for identifier in selected: st.text(ready[identifier]['filename'])
        st.caption('改变知识库、文档范围或任务会开启新会话；旧会话仍在“历史会话”。当前文字任务不分析图像像素，图注文字不等于已读图。')
    if st.button('开启新会话'):
        st.session_state.update(research_conversation=None, research_turns=[], research_receipt=None)
        st.rerun()
    if not ready:
        st.warning('当前知识库还没有可阅读论文。请进入左侧“文档库”，上传 PDF 并等待入库完成。')
    if mode == 'compare': st.info('分别从每篇论文取证，比较目标、队列、训练验证和局限。请选择 2–6 篇论文。')
    if mode == 'methods': st.info('重点寻找招募、纳入排除、主体队列、训练拆分与外部验证的证据。')
    if review: st.caption('每次支持 1–8 篇。按研究目的/发现、方法/样本、验证/局限分别取证，再生成草稿。可以继续要求调整结构或缩写。')
    blocked = not selected or (mode == 'compare' and not 2 <= len(selected) <= 6) or (review and not 1 <= len(selected) <= 8)
    if blocked:
        st.warning('尚未选择论文，请勾选至少一篇。' if not selected else ('多篇对照需要 2–6 篇，请调整范围。' if mode == 'compare' else '综述每次最多8篇，请使用“指定论文”缩小范围。'))
    st.markdown('**3 · 输入问题或写作要求**')
    if not st.session_state.research_turns:
        st.write('示例：围绕蛋白质组学诊断模型的队列建立与外部验证，撰写一篇中文综述，比较研究差异并提出研究空白。' if review else '示例：主体队列如何建立？ / 两篇论文的验证策略有何不同？')
    show_turns(api)
    question = st.chat_input('输入综述主题、目标读者与结构要求，按 Enter 生成草稿…' if review else '输入论文问题，按 Enter 发送；Shift+Enter 换行…', disabled=blocked)
    if question:
        requested_mode = 'review' if any(term in question.lower() for term in ('综述', 'literature review', '研究进展')) else mode
        if requested_mode == 'review' and mode != 'review':
            st.session_state.update(research_conversation=None, research_turns=[], research_scope=(kb_id, tuple(sorted(selected)), 'review'))
            st.session_state.research_next_navigation = '综述写作'
        with st.spinner('逐篇多维取证并撰写综述，可能需要1–3分钟…' if review else '检索所选论文并生成有引用的回答…'):
            result = api.post('/chat', json={'knowledge_base_id': kb_id, 'document_ids': requested_scope, 'message': question,
                'model_provider': provider.lower(), 'model_name': model, 'mode': requested_mode,
                'conversation_id': st.session_state.research_conversation})
            st.session_state.research_conversation = result.get('conversation_id')
            st.session_state.research_turns.append({'question': question, **result})
            st.session_state.research_receipt = result.get('receipt')
            st.rerun()
    with st.expander('高级：只查原文，不生成回答'):
        query = st.text_input('检索问题', key='research_inspect')
        if st.button('仅检索，不调用大模型', disabled=not selected or not query):
            evidence = api.post('/search', json={'knowledge_base_id': kb_id, 'document_ids': requested_scope, 'message': query, 'mode': mode})
            st.session_state['research_inspect_result'] = {'signature': signature, 'sources': evidence}
        previous = st.session_state.get('research_inspect_result')
        if previous and previous['signature'] == signature: sources_view(api, previous['sources'], 'inspect')


def vision_view(api, kb_id, docs):
    st.subheader('图表解读 · Qwen-VL')
    st.caption('选择一篇论文和一个物理页码，先看原图，再明确确认发送。该功能是指定页面视觉问答，不是全库图像向量搜索。')
    ready = {d['id']: d for d in docs if d['status'] == 'ready'}
    if not ready:
        st.info('请先在“文档库”上传论文，等待可阅读。'); return
    capability = api.get('/vision/capability')
    if not capability['configured']:
        st.warning('图表模型尚未配置。管理员需要在本机 .env 设置 DASHSCOPE_API_KEY 并重启后端；DeepSeek Key 不能通用。仍可预览页面。')
    if st.session_state.get('research_vision_doc') not in ready: st.session_state.research_vision_doc = next(iter(ready))
    chosen = st.selectbox('1 · 选择要读图的论文', list(ready), format_func=lambda key: ready[key]['filename'], key='research_vision_doc')
    if not 1 <= st.session_state.get('research_vision_page', 1) <= max(1, ready[chosen]['pages']): st.session_state.research_vision_page = 1
    page = st.number_input('2 · PDF物理页码（从1开始，可能与印刷页码不同）', min_value=1, max_value=max(1, ready[chosen]['pages']), step=1, key='research_vision_page')
    signature = (kb_id, (chosen,), 'vision', page)
    if st.session_state.research_scope != signature:
        st.session_state.update(research_scope=signature, research_conversation=None, research_turns=[], research_receipt=None)
    if st.button('预览所选页面（仅本地读取）'):
        st.session_state.research_vision_preview = (chosen, page, api.get(f'/documents/{chosen}/pages/{page}', binary=True))
    preview = st.session_state.get('research_vision_preview')
    if preview and preview[:2] == (chosen, page): st.image(preview[2], caption=f"{ready[chosen]['filename']} · PDF第{page}页")
    with st.form('vision_question'):
        question = st.text_area('3 · 想了解这张图什么？', placeholder='例如：解释图中的横纵轴、组间差异、误差线及这张图能够支持什么结论。', max_chars=4000)
        consent = st.checkbox(f"我有权分享该页，并同意将所选整页图像、问题及本会话必要历史发送到阿里云百炼（{capability['destination']}）", key=f'vision-consent-{chosen}-{page}')
        submitted = st.form_submit_button('发送所选页面并解读', disabled=not capability['configured'])
    if submitted:
        if not question.strip() or not consent:
            st.warning('请填写问题并确认页面发送授权。')
        else:
            with st.spinner('渲染所选页面并调用视觉模型…'):
                result = api.post('/vision/analyze', json={'document_id': chosen, 'page': int(page), 'question': question,
                    'consent': consent, 'conversation_id': st.session_state.research_conversation})
            st.session_state.research_conversation = result['conversation_id']
            st.session_state.research_turns.append({'question': question, **result})
            st.rerun()
    show_turns(api)


def management(api, kb_id, docs, can_write):
    st.subheader('文档库 · 上传与入库')
    st.info('这里用于添加和管理论文。入库完成后，进入左侧“阅读与问答”或“综述写作”使用。')
    st.caption('PDF 保存在本地；按内容哈希去重，同名新内容生成新版本。每个文件上限 50MB。')
    with st.form('research_upload', clear_on_submit=True):
        files = st.file_uploader('上传一篇或多篇 PDF', type=['pdf'], accept_multiple_files=True, disabled=not can_write)
        submitted = st.form_submit_button('上传并后台入库', disabled=not can_write)
    if submitted and files:
        st.session_state['research_upload_result'] = api.post(f'/knowledge-bases/{kb_id}/documents', files=[('files', (f.name, f.getvalue(), 'application/pdf')) for f in files])
        st.rerun()
    if st.session_state.get('research_upload_result'):
        for item in st.session_state['research_upload_result']['documents']:
            if item.get('error'): st.error(f"{item['filename']}：{item['error']}")
            else: st.info(f"{item['filename']}：" + ('内容已存在，未重复入库。' if item.get('duplicate') else '已加入后台任务，可刷新进度。'))
    if st.button('刷新文档和入库进度'): st.rerun()
    if docs:
        st.dataframe([{'论文': d['filename'], '版本': d['version'], '状态': STATUS.get(d['status'], d['status']), '页数': d['pages'], '文本块': d['chunks']} for d in docs], hide_index=True, width='stretch')
        chosen = st.selectbox('查看文档详情', [d['id'] for d in docs],
            format_func=lambda key: next(f"{d['filename']} · v{d['version']} · {STATUS.get(d['status'], d['status'])}" for d in docs if d['id'] == key))
        info = next(d for d in docs if d['id'] == chosen)
        st.caption(f"内容哈希：{info['sha256']} · 文档 ID：{info['id']}")
        if info.get('error'): st.error(info['error'])
        cols = st.columns(3)
        if cols[0].button('获取 PDF 下载', disabled=info['status'] in {'deleted', 'superseded'}):
            st.download_button('保存原始 PDF', api.get(f'/documents/{chosen}/file', binary=True), info['filename'], 'application/pdf')
        if cols[1].button('重新入库 / 恢复', disabled=not can_write or info['status'] in {'queued', 'processing'}):
            api.post(f'/documents/{chosen}/reindex'); st.rerun()
        confirmed = st.checkbox('确认移入回收站（原 PDF 保留，可恢复）', disabled=not can_write)
        if cols[2].button('移入回收站', disabled=not can_write or not confirmed or info['status'] == 'deleted'):
            api.delete(f'/documents/{chosen}'); st.rerun()
    jobs = api.get(f'/knowledge-bases/{kb_id}/jobs')
    if jobs:
        st.subheader('后台入库任务')
        st.dataframe([{'论文': j['filename'], '状态': STATUS.get(j['status'], j['status']), '进度%': j['progress'], '错误': j['error'] or ''} for j in jobs], hide_index=True, width='stretch')


def history_view(api, kb_id):
    st.subheader('我的历史阅读会话')
    for convo in api.get(f'/knowledge-bases/{kb_id}/conversations'):
        if convo['mode']=='agent': continue
        st.text(convo['title']); st.caption(f"{MODES.get(convo['mode'], convo['mode'])} · {len(json.loads(convo['scope']))} 篇论文")
        if st.button('恢复此会话', key='resume-' + convo['id']):
            st.session_state['research_pending_resume'] = convo; st.rerun()


def access_view(api, kb_id, actor, access_role, auth_mode):
    if access_role != 'owner':
        st.info('仅知识库所有者或管理员可管理权限和查看审计。'); return
    st.subheader('访问控制与审计')
    if auth_mode == 'local':
        st.info('本机开发模式只允许回环地址访问。多人部署请按指南启用 accounts 模式和 HTTPS。')
    else:
        if actor['role'] == 'admin':
            with st.expander('创建用户'):
                with st.form('create_research_user', clear_on_submit=True):
                    username = st.text_input('新用户名'); password = st.text_input('初始密码（至少 12 字符）', type='password')
                    role = st.selectbox('系统角色', ['viewer', 'editor', 'admin'])
                    if st.form_submit_button('创建用户'):
                        api.post('/users', json={'username': username, 'password': password, 'role': role}); st.success('已创建')
            for user in api.get('/users'):
                st.text(f"{user['username']} · {user['role']}" + (' · 已停用' if user['disabled'] else ''))
                if user['id'] != actor['id'] and not user['disabled'] and st.button('停用账号并撤销登录', key='disable-' + user['id']):
                    api.post(f"/users/{user['id']}/disable"); st.rerun()
        with st.form('share_research_base'):
            username = st.text_input('授权给已有用户'); role = st.selectbox('知识库权限', ['viewer', 'editor'])
            if st.form_submit_button('保存授权'):
                api.request('PUT', f'/knowledge-bases/{kb_id}/members', json={'username': username, 'role': role}); st.success('已授权')
        for member in api.get(f'/knowledge-bases/{kb_id}/members'):
            st.text(f"{member['username']} · {member['role']}")
            if st.button('撤销授权', key='unshare-' + member['user_id']):
                api.delete(f"/knowledge-bases/{kb_id}/members/{member['user_id']}"); st.rerun()
    st.caption('操作审计不保存密钥、密码或论文正文。会话正文另保存在本机数据库。')
    rows = api.get(f'/knowledge-bases/{kb_id}/audit')
    st.dataframe([{'时间': datetime.fromtimestamp(r['created'], ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M:%S'),
        '操作者': r['actor'], '操作': r['action'], '对象': r['target_id'], '记录': r['details']} for r in rows], hide_index=True, width='stretch')


def main():
    st.set_page_config(page_title='ScholarRAG-Agent · 研证', page_icon='📚', layout='wide')
    st.markdown('''<style>
    .stApp h1{font-size:clamp(1.4rem,3vw,2rem);line-height:1.3;letter-spacing:-.015em}
    .stApp h2{font-size:1.3rem;line-height:1.5;letter-spacing:-.02em}
    .stApp h3{font-size:1.15rem;line-height:1.5;letter-spacing:-.02em}
    [data-testid="stMarkdownContainer"] table{display:block;max-width:100%;overflow-x:auto;font-size:.9rem}
    [data-testid="stSidebar"]{border-right:1px solid #e4e9f2}
    [data-testid="stChatMessage"]{border:1px solid #e4e9f2;border-radius:12px;padding:1rem;margin-bottom:.8rem}
    [data-testid="stChatInput"]{border:1px solid #b9c8e4;border-radius:14px}
    .block-container{padding-top:2.5rem;padding-bottom:6rem;max-width:1280px}
    </style>''', unsafe_allow_html=True)
    preserve_legacy_uploads()
    for key, value in {'research_token': None, 'research_conversation': None, 'research_turns': [], 'research_scope': None, 'research_receipt': None}.items():
        st.session_state.setdefault(key, value)
    st.title('ScholarRAG-Agent · 研证')
    st.caption('连续科研问答 · 图文证据检索 · 可追溯综述 ｜ 结论与证据分别核验')
    try:
        api = ResearchAPI(st.session_state.research_token)
        auth_mode = api.get('/auth/mode')['mode']
        if auth_mode == 'accounts' and not st.session_state.research_token:
            st.subheader('登录研究工作台')
            st.caption('使用管理员分配的账号登录。论文权限由知识库成员设置决定。')
            with st.form('research_login', clear_on_submit=True):
                username = st.text_input('用户名'); password = st.text_input('密码', type='password')
                if st.form_submit_button('登录'):
                    st.session_state.research_token = api.post('/auth/login', json={'username': username, 'password': password})['token']; st.rerun()
            st.stop()
        actor = api.get('/auth/me'); bases = api.get('/knowledge-bases')
        with st.sidebar:
            st.subheader('研证 Research'); st.caption(f"{actor['username']} · " + ('本地开发模式' if auth_mode == 'local' else '账号模式'))
            if auth_mode == 'accounts' and st.button('退出登录'):
                api.post('/auth/logout'); st.session_state.clear(); st.rerun()
            if actor['role'] != 'viewer':
                with st.expander('＋ 新建知识库'):
                    with st.form('create_research_base', clear_on_submit=True):
                        name = st.text_input('新建知识库名称', placeholder='例如：神经退行性疾病论文')
                        if st.form_submit_button('创建知识库') and name.strip():
                            st.session_state['research_next_kb'] = api.post('/knowledge-bases', json={'name': name})['id']; st.rerun()
            if not bases:
                st.info('请先创建知识库；只读用户请联系管理员授权。'); st.stop()
            mapping = {b['id']: b for b in bases}
            pending = st.session_state.pop('research_pending_resume', None)
            if pending:
                scope = json.loads(pending['scope'])
                restored_turns = api.get(f"/conversations/{pending['id']}/messages")
                st.session_state.update(research_kb=pending['kb_id'], research_scope_kind='指定论文', research_selected_docs=scope,
                    research_mode=pending['mode'] if pending['mode'] in {'qa', 'methods', 'compare'} else 'qa', research_conversation=pending['id'], research_receipt=restored_turns[-1].get('receipt') if restored_turns else None,
                    research_turns=restored_turns, research_scope=(pending['kb_id'], tuple(sorted(scope)), pending['mode']))
                st.session_state.research_navigation = {'review': '综述写作', 'vision': '图表解读'}.get(pending['mode'], '阅读与问答')
                if pending['mode'] == 'vision' and restored_turns:
                    first = restored_turns[-1]['sources'][0] if restored_turns[-1].get('sources') else None
                    if first:
                        st.session_state.update(research_vision_doc=first['doc_id'], research_vision_page=first['page'],
                            research_scope=(pending['kb_id'], tuple(sorted(scope)), 'vision', first['page']))
            next_kb = st.session_state.pop('research_next_kb', None)
            if next_kb: st.session_state.research_kb = next_kb
            if st.session_state.get('research_kb') not in mapping: st.session_state.research_kb = next(iter(mapping))
            kb_id = st.selectbox('当前知识库', list(mapping), format_func=lambda key: mapping[key]['name'], key='research_kb')
            st.caption(f"可阅读论文 {mapping[kb_id]['documents']} · 文本块 {mapping[kb_id]['chunks']}")
            next_navigation = st.session_state.pop('research_next_navigation', None)
            if next_navigation: st.session_state.research_navigation = next_navigation
            navigation = st.radio('工作区', NAVIGATION, key='research_navigation')
            with st.expander('模型与数据使用说明'):
                provider = st.selectbox('文字回答服务', get_supported_llm(), key='research_provider')
                model = st.selectbox('文字回答模型', get_supported_models(provider), key='research_model')
                st.caption('文字任务只发送问题、必要历史与所选文本证据。图表任务使用独立的Qwen-VL，须另行确认页面发送。')
            with st.expander('使用帮助与旧论文说明'):
                st.write('文档库：上传和管理；阅读与问答：提问和对照；综述写作：生成可编辑草稿；图表解读：指定单页读图。')
                st.write('旧数据没有删除。旧版论文如果未显示在文档列表中，请重新上传，以建立文件名、版本和原文页码档案。')
        docs = api.get(f'/knowledge-bases/{kb_id}/documents')
        if pending: st.success('已恢复历史会话，并自动打开对应工作区。')
        valid = {d['id'] for d in docs if d['status'] == 'ready'}
        if 'research_selected_docs' in st.session_state:
            st.session_state.research_selected_docs = [i for i in st.session_state.research_selected_docs if i in valid]
        st.caption(f"当前知识库：{mapping[kb_id]['name']}  /  {navigation}")
        from components.scholar_workbench import agent_view,figures_view,matrix_view,evaluation_view
        can_write=actor['role']!='viewer' and mapping[kb_id]['access_role'] in {'owner','editor'}
        if navigation=='科研Agent':agent_view(api,kb_id,docs,provider,model)
        elif navigation=='图表库与检索':figures_view(api,kb_id,docs,can_write)
        elif navigation=='证据矩阵':matrix_view(api,kb_id)
        elif navigation=='评测与交付':evaluation_view(api,actor)
        elif navigation in {'阅读与问答', '综述写作'}: reading(api, kb_id, docs, provider, model, review=navigation == '综述写作')
        elif navigation == '图表解读': vision_view(api, kb_id, docs)
        elif navigation == '文档库': management(api, kb_id, docs, actor['role'] != 'viewer' and mapping[kb_id]['access_role'] in {'owner', 'editor'})
        elif navigation == '历史会话': history_view(api, kb_id)
        else: access_view(api, kb_id, actor, mapping[kb_id]['access_role'], auth_mode)
    except Exception as error:
        st.error(str(error))
        if '401' in str(error) and st.button('重新登录'):
            st.session_state.clear(); st.rerun()
        else:
            st.info('请检查后端是否就绪，或刷新页面重试。')
            if st.button('重新连接'):
                st.rerun()
