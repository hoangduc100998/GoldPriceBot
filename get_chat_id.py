from getpass import getpass
import requests
try:
    token=getpass('Telegram bot token: ')
    r=requests.get(f'https://api.telegram.org/bot{token}/getUpdates',timeout=20)
    data=r.json()
    if not data.get('ok'): print('Không lấy được cập nhật. Kiểm tra token hoặc webhook.')
    else:
        chats={str(m['chat']['id']) for u in data['result'] for m in [u.get('message',{})] if 'chat' in m}
        print('Chat ID:', ', '.join(sorted(chats)) or 'Chưa có tin nhắn. Gửi /start cho bot rồi thử lại.')
except Exception: print('Lỗi kết nối hoặc dữ liệu Telegram.')
