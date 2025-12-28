import threading
import urllib.request
import urllib.parse
import json
import time

class Notifier:
    """
    消息推送工具类 (异步非阻塞)
    """
    @staticmethod
    def send(config, title, content=""):
        if not config.notify_enabled or not config.notify_url:
            return
        
        # 在独立线程中发送，避免卡顿
        threading.Thread(target=Notifier._send_sync, args=(config, title, content)).start()

    @staticmethod
    def _send_sync(config, title, content):
        url = config.notify_url.strip()
        ntype = config.notify_type
        
        full_msg = f"{title}\n{content}" if content else title
        
        try:
            req = None
            
            # 1. Server酱 (WeChat) / PushPlus
            # 格式: https://sc.ftqq.com/[KEY].send?text=...&desp=...
            if ntype == 'ServerChan' or ntype == 'PushPlus':
                params = urllib.parse.urlencode({'text': title, 'desp': content, 'title': title, 'content': content})
                if '?' in url:
                    full_url = f"{url}&{params}"
                else:
                    full_url = f"{url}?{params}"
                req = urllib.request.Request(full_url)

            # 2. Discord Webhook
            # POST JSON: {"content": "msg"}
            elif ntype == 'Discord':
                headers = {
                    'Content-Type': 'application/json',
                    'User-Agent': 'Mozilla/5.0'
                }
                payload = json.dumps({"content": f"**{title}**\n{content}"}).encode('utf-8')
                req = urllib.request.Request(url, data=payload, headers=headers, method='POST')

            # 3. Bark (iOS)
            # GET: https://api.day.app/[KEY]/[Title]/[Content]
            elif ntype == 'Bark':
                # 确保 URL 结尾没有 /
                base_url = url.rstrip('/')
                safe_title = urllib.parse.quote(title)
                safe_content = urllib.parse.quote(content) if content else "Details"
                full_url = f"{base_url}/{safe_title}/{safe_content}"
                req = urllib.request.Request(full_url)

            # 4. DingTalk (钉钉)
            # POST JSON: {"msgtype": "text", "text": {"content": "..."}}
            elif ntype == 'DingTalk':
                headers = {'Content-Type': 'application/json'}
                data = {
                    "msgtype": "text",
                    "text": {
                        "content": f"{title}\n{content}"
                    }
                }
                payload = json.dumps(data).encode('utf-8')
                req = urllib.request.Request(url, data=payload, headers=headers, method='POST')

            # 5. Feishu (飞书)
            # POST JSON: {"msg_type": "text", "content": {"text": "..."}}
            elif ntype == 'Feishu':
                headers = {'Content-Type': 'application/json'}
                data = {
                    "msg_type": "text",
                    "content": {
                        "text": f"{title}\n{content}"
                    }
                }
                payload = json.dumps(data).encode('utf-8')
                req = urllib.request.Request(url, data=payload, headers=headers, method='POST')

            # 4. Custom / Generic GET (Telegram, etc.)
            # 直接请求 URL，不做特殊处理 (用户需自己把参数拼在 URL 里)
            else:
                # 如果是 Telegram，用户可以填 https://api.telegram.org/botXXX/sendMessage?chat_id=YYY&text=
                # 我们简单追加 text 参数
                safe_msg = urllib.parse.quote(full_msg)
                if '?' in url:
                    full_url = f"{url}&text={safe_msg}&content={safe_msg}"
                else:
                    full_url = f"{url}?text={safe_msg}"
                req = urllib.request.Request(full_url)

            # 执行请求
            if req:
                with urllib.request.urlopen(req, timeout=5) as response:
                    pass # Success
                    
        except Exception as e:
            print(f"Notification Error: {e}")