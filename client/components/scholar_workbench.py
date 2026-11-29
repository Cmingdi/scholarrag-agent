"""Explicit research tasks backed by durable runs and private persistent sessions."""
import json
import streamlit as st


@st.fragment(run_every=1.0)
def run_progress(api, run_id):
    run=api.get('/scholar/runs/'+run_id)
    key='scholar-events-'+run_id
    cached=st.session_state.setdefault(key,{'cursor':0,'draft':'','steps':[]})
    events=api.get(f"/scholar/runs/{run_id}/events",params={'after':cached['cursor']})
    for event in events:
        cached['cursor']=event['id']
        if event['kind']=='token': cached['draft']+=event['payload']['text']
        if event['kind']=='reset_draft':cached['draft']=''
        if event['kind']=='step': cached['steps'].append(event['payload']['step'])
    st.caption('执行进度：'+' → '.join(dict.fromkeys(cached['steps'])))
    if run.get('conversation_id'): st.session_state.scholar_next_session=run['conversation_id']
    if run['status'] in {'queued','running'}:
        st.info('正在执行。流式草稿尚未完成引用核验，请等待正式结果。')
        if cached['draft']: st.markdown(cached['draft'])
        if st.button('取消本次生成',key='cancel-'+run_id):
            api.post('/scholar/runs/'+run_id+'/cancel');st.rerun()
    elif run['status']=='awaiting_confirmation':
        detail=run['result']
        st.warning(detail['question'])
        if detail['type']=='clarification':
            answer=st.text_input('请明确论文名称或第几篇',key='clarify-'+run_id)
            if st.button('明确对象并继续',key='continue-'+run_id,disabled=not answer.strip()):
                api.post('/scholar/runs/'+run_id+'/resume',json={'clarification':answer});st.rerun()
        else:
            candidates={f['id']:f for f in detail['figures']}
            chosen=st.selectbox('核对即将发送的图表',list(candidates),
                format_func=lambda key:f"{candidates[key]['filename']} · {candidates[key]['label']} · PDF第{candidates[key]['page']}页",key='consent-figure-'+run_id)
            selected_figures=st.multiselect('本次授权发送哪些图表（最多3张）',list(candidates),default=[chosen],
                format_func=lambda key:candidates[key]['filename']+' · '+candidates[key]['label'],max_selections=3,key='consent-set-'+run_id)
            st.caption(candidates[chosen]['caption'][:700])
            cache=st.session_state.setdefault('scholar_figure_previews',{})
            if chosen not in cache:
                if len(cache)>=8:cache.pop(next(iter(cache)))
                cache[chosen]=api.get('/scholar/figures/'+chosen+'/image',binary=True)
            st.image(cache[chosen],caption='候选裁剪区域。自动定位可能有误，请核对后再授权。')
            consent=st.checkbox('确认有权分享所示区域，同意将该图像与问题发送至阿里云百炼。',key='consent-'+run_id)
            if st.button('确认发送并继续',key='approve-'+run_id,disabled=not consent or not selected_figures):
                api.post('/scholar/runs/'+run_id+'/resume',json={'consent':True,'figure_ids':selected_figures});st.rerun()
            if st.button('不发送图像，按文字证据继续',key='reject-'+run_id):
                api.post('/scholar/runs/'+run_id+'/resume',json={'consent':False});st.rerun()
        if st.button('取消这个任务',key='cancel-paused-'+run_id):
            api.post('/scholar/runs/'+run_id+'/cancel');st.rerun()
    elif run['status']=='interrupted':
        st.warning('服务重启导致任务中断。恢复可能再次调用模型并计费，已保存的会话不会丢失。')
        if st.button('确认重试并恢复检查点',key='recover-'+run_id):
            api.post('/scholar/runs/'+run_id+'/resume',json={'confirm_retry':True});st.rerun()
    else:
        st.session_state.scholar_last_run=run
        st.session_state.scholar_active_run=None
        if run['status']=='failed': st.session_state.scholar_error=run.get('error','执行失败')
        elif run['status']=='cancelled': st.session_state.scholar_error='已取消。上游已处理的请求仍可能计费。'
        st.rerun()


def agent_view(api,kb_id,docs,provider,model):
    from components.research_workbench import sources_view,receipt_view
    st.subheader('连续科研问答 · ScholarRAG-Agent')
    st.caption('一个会话保存固定文献集合与论文顺序，研究任务可以从文字切换到读图、矩阵和综述。图像发送前会停下来请你确认。')
    rows=api.get('/scholar/sessions',params={'kb_id':kb_id})
    sessions={r['id']:r for r in rows if not r['deleted']}
    pending=st.session_state.pop('scholar_next_session',None)
    if pending in sessions or pending=='new': st.session_state.scholar_session_select=pending
    if st.session_state.get('scholar_session_select') not in {'new',*sessions}: st.session_state.scholar_session_select='new'
    selected=st.selectbox('新建或切换科研会话',['new',*sessions],format_func=lambda key:'＋ 新建会话' if key=='new' else sessions[key]['title']+' · '+key[:8],key='scholar_session_select',disabled=bool(st.session_state.get('scholar_active_run')))
    ready={d['id']:d for d in docs if d['status']=='ready'}
    active=st.session_state.get('scholar_active_run')
    if active and api.get('/scholar/runs/'+active)['kb_id']!=kb_id:
        st.warning('另一个知识库还有未完成任务。请切回该库完成确认或取消；当前不展示其他库的草稿。');return
    if selected=='new':
        collections=api.get('/scholar/collections',params={'kb_id':kb_id})
        with st.expander('使用或保存我的文献集合'):
            sets={r['id']:r for r in collections}
            if sets:
                choice=st.selectbox('已保存集合',list(sets),format_func=lambda key:sets[key]['name'])
                if st.button('载入该集合'):
                    st.session_state.scholar_next_docs=json.loads(sets[choice]['scope']) if isinstance(sets[choice]['scope'],str) else sets[choice]['scope'];st.rerun()
        next_docs=st.session_state.pop('scholar_next_docs',None)
        if next_docs is not None: st.session_state.scholar_docs=[i for i in next_docs if i in ready]
        if 'scholar_docs' in st.session_state: st.session_state.scholar_docs=[i for i in st.session_state.scholar_docs if i in ready]
        scope=st.multiselect('选择本会话论文，顺序即“第一篇、第二篇…”的顺序',list(ready),format_func=lambda key:ready[key]['filename'],max_selections=20,key='scholar_docs',disabled=bool(active))
        name=st.text_input('集合名称（可选）',key='scholar_collection_name')
        if st.button('保存此文献集合',disabled=not scope or not name.strip()):
            api.post('/scholar/collections',json={'knowledge_base_id':kb_id,'name':name,'document_ids':scope});st.success('已保存')
        session_id=None;messages=[]
    else:
        current=api.get('/scholar/sessions/'+selected)
        scope=current['state'].get('paper_order',current['scope']);session_id=selected
        messages=api.get('/conversations/'+selected+'/messages')
        with st.expander('会话管理、论文顺序和导出'):
            for i,identifier in enumerate(scope,1):st.text(f"第{i}篇："+next((d['filename'] for d in docs if d['id']==identifier),'来源已移除'))
            title=st.text_input('会话名称',value=current['title'],key='rename-'+selected)
            next_scope=st.multiselect('调整文献范围后另建会话（保留主题，重新取证）',list(ready),default=[i for i in scope if i in ready],format_func=lambda key:ready[key]['filename'],max_selections=20,key='fork-'+selected,disabled=bool(active))
            if st.button('以新范围继续研究',disabled=bool(active) or not next_scope):
                st.session_state.scholar_next_session=api.post('/scholar/sessions/'+selected+'/fork',json={'document_ids':next_scope})['conversation_id'];st.rerun()
            if st.button('保存会话名称'):api.request('PATCH','/scholar/sessions/'+selected,json={'title':title});st.rerun()
            if st.button('归档会话（可恢复）',disabled=bool(active)):
                api.delete('/scholar/sessions/'+selected);st.session_state.scholar_next_session='new';st.rerun()
            for format in ('md','json','csv','docx'):
                if st.button('准备 '+format.upper()+' 导出',key='export-'+format):
                    content=api.get('/scholar/sessions/'+selected+'/export',params={'format':format},binary=True)
                    st.download_button('下载 '+format.upper(),content,'scholar-export.'+format,key='download-'+format)
        if st.button('重新生成最近回答（保留旧版，可能计费）',disabled=bool(active) or not messages):
            st.session_state.scholar_active_run=api.post('/scholar/sessions/'+selected+'/regenerate')['run_id'];st.rerun()
    st.info(f"当前会话：{'新会话' if not session_id else sessions[selected]['title']} ｜ {len(scope)}篇 ｜ 历史只用于理解问题，科研事实重新取证。")
    task=st.selectbox('本次任务',['auto','qa','compare','vision','matrix','review'],
        format_func=lambda key:{'auto':'自动识别','qa':'连续问答','compare':'跨论文比较','vision':'自动找图并解读','matrix':'证据矩阵','review':'图文证据综述'}[key],key='scholar_task',disabled=bool(active))
    retrieval=st.selectbox('检索策略',['hybrid','baseline','hybrid_rerank','neural'],format_func=lambda key:{'hybrid':'自动跨语言检索（默认）','baseline':'原始向量基线（不启用跨语言）','hybrid_rerank':'关键词后排序（跨语言不推荐）','neural':'本地神经重排（中文先本地翻译）'}[key],disabled=bool(active))
    include_visual=st.checkbox('综述时主动寻找尚未解读的图表，并在发送前逐次确认（每轮最多3张，按量计费）',disabled=bool(active))
    with st.expander('本地检索翻译预览与纠错（不调用收费API）'):
        original=st.text_area('要修订的独立检索问题（可从取证记录复制）',key='local-translation-original')
        if st.button('本地预览英文检索问题',disabled=not original.strip() or bool(active)):
            st.session_state.local_translation=api.post('/scholar/translation/preview',json={'query':original})
        if st.session_state.get('local_translation'):st.json(st.session_state.local_translation)
        corrected=st.text_area('人工修订英文检索问题（仅对本账号生效）',key='local-translation-correction')
        if st.button('保存我的检索译文',disabled=not original.strip() or not corrected.strip() or bool(active)):
            api.post('/scholar/translation/correct',json={'query':original,'english':corrected});st.success('已保存个人检索译文，论文与证据未改变。')
    for i,turn in enumerate(messages[-40:]):
        with st.chat_message('user'):st.text(turn['question'])
        with st.chat_message('assistant'):
            st.markdown(turn['answer']);sources_view(api,turn['sources'],f'scholar-{selected}-{i}');receipt_view(turn.get('receipt'))
    last=st.session_state.get('scholar_last_run')
    if last and last.get('conversation_id')==session_id and last['status']=='failed':
        if st.button('确认重试失败步骤（可能再次计费）'):
            api.post('/scholar/runs/'+last['id']+'/resume',json={'confirm_retry':True});st.session_state.scholar_active_run=last['id'];st.rerun()
    if last and last.get('conversation_id')==session_id and (last.get('result') or {}).get('claims'):
        with st.expander('论断核验：定位检查与语义判断分开'):
            claims={r['claim_id']:r for r in last['result']['claims']}
            choice=st.selectbox('选择论断',list(claims),format_func=lambda key:claims[key]['text'][:100])
            if st.button('查看原文与核验记录'):
                st.session_state.scholar_claim=api.get('/scholar/claims/'+choice)
            claim=st.session_state.get('scholar_claim')
            if claim and claim['claim_id']==choice:
                for link in claim['links']:
                    st.write(link['support_status']+' · '+link['reviewer']);st.text(link['evidence']['source_text']);st.caption(link['reason'])
                    st.json(link['checks'] if isinstance(link['checks'],dict) else json.loads(link['checks']))
                if st.button('查看人工复核历史'):
                    st.json(api.get('/scholar/claims/'+choice+'/review-history'))
                consent=st.checkbox('同意将本论断及原文证据发送给DeepSeek进行辅助审核（按量计费，非人工审核）')
                if st.button('运行模型辅助审核',disabled=not consent):
                    st.session_state.scholar_claim=api.post('/scholar/claims/'+choice+'/assess');st.rerun()
                if claim['links']:
                    link_id=st.selectbox('人工复核证据', [l['evidence_id'] for l in claim['links']])
                    status=st.selectbox('我的支持性标注',['无法判断','支持','部分支持','冲突','证据不足'])
                    reason=st.text_input('复核理由')
                    if st.button('保存我的人工标注',disabled=not reason.strip()):
                        api.post('/scholar/claims/'+choice+'/review',json={'evidence_id':link_id,'status':status,'reason':reason});st.success('已保存用户标注')
    if st.session_state.get('scholar_error'):st.warning(st.session_state.pop('scholar_error'))
    if active:run_progress(api,active)
    invalid_scope=any(identifier not in ready for identifier in scope)
    if invalid_scope:st.warning('原会话有失效文献。请在会话管理中调整范围另建会话，重新取证。')
    question=st.chat_input('可以问“第二篇为什么不同”“它的Figure 3支持吗”“第三篇也有这个问题吗”…',disabled=not scope or bool(active) or invalid_scope)
    if question:
        st.session_state.scholar_active_run=api.post('/scholar/runs',json={'knowledge_base_id':kb_id,'document_ids':scope,'message':question,
            'conversation_id':session_id,'task':task,'retrieval_mode':retrieval,'model_provider':provider.lower(),'model_name':model,'include_visual':include_visual})['run_id']
        st.rerun()
    with st.expander('恢复归档会话'):
        for row in rows:
            if row['deleted'] and st.button('恢复：'+row['title'],key='restore-'+row['id']):api.post('/scholar/sessions/'+row['id']+'/restore');st.rerun()


def figures_view(api,kb_id,docs,can_write):
    st.subheader('全库图表目录与检索')
    st.caption('依据图号、图注、相关正文和文件名检索；这是文本/元数据索引，不是图像Embedding。候选区域需人工核对。')
    query=st.text_input('找什么图？',placeholder='例如：Figure 3 / validation / 循环寿命')
    items=api.get('/scholar/figures',params={'kb_id':kb_id,'query':query})
    if not items:st.info('没有匹配图表。可选择论文重新扫描；无图注/扫描版可能需要人工处理。')
    else:
        mapping={r['id']:r for r in items}
        choice=st.selectbox('检索结果',list(mapping),format_func=lambda key:f"{mapping[key]['filename']} · {mapping[key]['label']} · 第{mapping[key]['page']}页")
        item=mapping[choice];st.text(item['caption']);st.caption(item['status'])
        st.image(api.get('/scholar/figures/'+choice+'/image',binary=True))
        if can_write:
            with st.expander('修正裁剪区域（PDF点坐标）'):
                if st.button('本地查找子图候选和标签'):
                    st.session_state['panels-'+choice]=api.get('/scholar/figures/'+choice+'/panels')
                panel_info=st.session_state.get('panels-'+choice)
                if panel_info:
                    st.json(panel_info)
                    st.caption('候选不是已核验分图。请将所需区域坐标填入下方，保存为新裁剪版本。')
                values=[st.number_input(label,value=float(value),key=choice+label) for label,value in zip(['x0','y0','x1','y1'],item['bbox'])]
                if st.button('保存新裁剪版本'):
                    api.request('PATCH','/scholar/figures/'+choice,json={'bbox':values});st.rerun()
    ready={d['id']:d for d in docs if d['status']=='ready'}
    if ready and can_write:
        chosen=st.selectbox('重新发现图表或修正文献信息',list(ready),format_func=lambda key:ready[key]['filename'])
        if st.button('仅本地重新扫描该论文'):api.post('/scholar/papers/'+chosen+'/scan');st.rerun()
        meta=api.get('/scholar/papers/'+chosen+'/metadata')['fields']
        with st.form('metadata-'+chosen):
            fields={key:st.text_input(label,value=meta.get(key,'')) for key,label in [('title','标题'),('authors','作者'),('year','年份'),('doi','DOI'),('journal','期刊')]}
            if st.form_submit_button('保存人工元数据'):api.request('PUT','/scholar/papers/'+chosen+'/metadata',json={'fields':fields});st.success('已保存；不会编造缺失项')


def matrix_view(api,kb_id):
    st.subheader('可追溯证据矩阵')
    st.caption('在科研Agent中生成“矩阵”或“综述”后出现。自动字段是原文摘录和待核验项；编辑不会自动变成已验证事实。')
    rows=api.get('/scholar/matrix',params={'kb_id':kb_id})
    if not rows:st.info('尚无矩阵。请到“科研Agent”选择文献并生成证据矩阵。');return
    data=[{'矩阵ID':r['id'],'论文':r['filename'],'状态':r['status'],**{k:(v.get('value') or '证据未提供') for k,v in r['fields'].items()}} for r in rows]
    st.dataframe(data,hide_index=True,width='stretch')
    import pandas as pd
    safe_data=[{key:("'"+str(value) if str(value).lstrip().startswith(('=','+','-','@')) else value) for key,value in row.items()} for row in data]
    st.download_button('导出矩阵CSV',pd.DataFrame(safe_data).to_csv(index=False).encode('utf-8-sig'),'evidence-matrix.csv','text/csv')
    st.download_button('导出矩阵与证据JSON',json.dumps(rows,ensure_ascii=False,indent=2),'evidence-matrix.json','application/json')
    active={r['id']:r for r in rows if r['status']!='stale'}
    if active:
        identifier=st.selectbox('编辑矩阵行',list(active),format_func=lambda key:active[key]['filename']+' · '+key[:8])
        row=active[identifier]
        field=st.selectbox('字段',list(row['fields']))
        value=st.text_area('人工修订值',value=row['fields'][field].get('value') or '',key=identifier+field)
        st.caption('关联证据：'+', '.join(row['fields'][field].get('evidence_ids',[])))
        if st.button('保存修订（保留待核验状态）'):
            api.request('PATCH','/scholar/matrix/'+identifier,json={'revision':row['revision'],'fields':{field:value}});st.rerun()


def evaluation_view(api,actor):
    st.subheader('评测与交付证据')
    if actor['role']!='admin':st.info('仅管理员可查看本机验收汇总。');return
    report=api.get('/scholar/evaluation/latest')
    st.json(report)
    st.caption('合成集结果只代表该固定测试集；未标注指标显示未评测，不将模型自评当成人工评分。完整报告位于项目根目录。')
