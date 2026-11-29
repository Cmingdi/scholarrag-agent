import requests
import time
from utils.config import API_URL


class ResearchAPI:
    def __init__(self, token=None):
        self.headers = {'Authorization': f'Bearer {token}'} if token else {}

    def request(self, method, path, binary=False, **kwargs):
        for attempt in range(3 if method == 'GET' else 1):
            try:
                response = requests.request(method, API_URL + '/research' + path, headers=self.headers, timeout=(5, 300), **kwargs)
                break
            except requests.Timeout:
                raise RuntimeError('请求等待超时。入库任务可能仍在继续；问答可稍后检查“历史会话”，避免重复提交。') from None
            except requests.ConnectionError:
                if method == 'GET' and attempt < 2:
                    time.sleep(1)
                    continue
                raise RuntimeError('后端正在启动或暂不可用，请稍等后重新连接。') from None
        if not response.ok:
            try:
                detail = response.json().get('detail', '请求失败')
            except ValueError:
                detail = '服务响应异常，请查看后端日志'
            request_id = response.headers.get('X-Request-ID')
            suffix = f' · 请求编号 {request_id}' if request_id else ''
            raise RuntimeError(f'{response.status_code} · {detail}{suffix}')
        return response.content if binary else response.json()

    def get(self, path, **kwargs):
        return self.request('GET', path, **kwargs)

    def post(self, path, **kwargs):
        return self.request('POST', path, **kwargs)

    def delete(self, path):
        return self.request('DELETE', path)
