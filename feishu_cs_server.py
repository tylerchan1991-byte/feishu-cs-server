#!/usr/bin/env python3
"""
飞书客服处理服务
接收 webhook，处理日语客服，更新飞书表格
"""

import json
import os
from http.server import HTTPServer, BaseHTTPRequestHandler
from datetime import datetime
import urllib.request

# 飞书表格配置
FEISHU_APP_ID = os.getenv('FEISHU_APP_ID', 'cli_a9122936aef89cb5')
FEISHU_APP_SECRET = os.getenv('FEISHU_APP_SECRET', 'nOI24Tx8mX2hJ2tZOrhpthWrzGK8sI47')
FEISHU_BASE_ID = os.getenv('FEISHU_BASE_ID', 'NQombgzMDa3LKcs1RTOc00SYnv2')
FEISHU_TABLE_ID = os.getenv('FEISHU_TABLE_ID', 'tblrA8ae8tgeMgtZ')

class FeishuAPI:
    """飞书 API 客户端"""
    
    def __init__(self, app_id=None, app_secret=None):
        self.app_id = app_id
        self.app_secret = app_secret
        self.access_token = None
        self.base_url = "https://open.feishu.cn/open-apis"
        
    def get_tenant_access_token(self):
        """获取租户访问令牌"""
        if not self.app_id or not self.app_secret:
            return None
            
        url = f"{self.base_url}/auth/v3/tenant_access_token/internal"
        payload = {
            "app_id": self.app_id,
            "app_secret": self.app_secret
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode('utf-8'),
            headers={'Content-Type': 'application/json'},
            method='POST'
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                data = json.loads(response.read().decode('utf-8'))
                return data.get('tenant_access_token')
        except Exception as e:
            print(f"获取token失败: {e}")
            return None
    
    def update_record(self, base_id, table_id, record_id, fields):
        """更新表格记录"""
        if not self.access_token:
            self.access_token = self.get_tenant_access_token()
        
        url = f"{self.base_url}/bitable/v1/apps/{base_id}/tables/{table_id}/records/{record_id}"
        payload = {"fields": fields}
        
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode('utf-8'),
            headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {self.access_token}'
            },
            method='PUT'
        )
        
        try:
            with urllib.request.urlopen(req, timeout=10) as response:
                return json.loads(response.read().decode('utf-8'))
        except Exception as e:
            print(f"更新记录失败: {e}")
            return None



class CustomerServiceProcessor:
    """客服处理器 - 使用Kimi AI"""
    
    def __init__(self):
        self.feishu = FeishuAPI(FEISHU_APP_ID, FEISHU_APP_SECRET)
    
    def process_and_update(self, record_id, jp_text, notes=''):
        """
        处理客户咨询并更新飞书表格
        """
        # 1. AI 处理
        result = self.process(jp_text, notes)
        
        # 2. 更新飞书表格
        fields = {
            "中文翻译+需求判断": result["中文翻译+需求判断"],
            "日语回复": result["日语回复"],
            "处理状态": "已完成",
            "处理时间": result["处理时间"]
        }
        
        update_result = self.feishu.update_record(
            FEISHU_BASE_ID, 
            FEISHU_TABLE_ID, 
            record_id, 
            fields
        )
        
        return {
            "status": "success" if update_result and update_result.get('code') == 0 else "failed",
            "record_id": record_id,
            "ai_result": result,
            "feishu_response": update_result
        }
    
    def process(self, jp_text, notes=''):
        """
        处理客户咨询 - 返回翻译、分析、回复
        """
        analysis = self._analyze(jp_text, notes)
        reply = self._generate_reply(jp_text, notes)
        
        return {
            "中文翻译+需求判断": analysis,
            "日语回复": reply,
            "处理状态": "已完成",
            "处理时间": datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        }
    
    def _analyze(self, jp_text, notes):
        """分析客户需求"""
        # 使用Kimi AI处理 - 通过外部调用或内置能力
        # 这里先返回格式示例，实际部署时接入AI
        return f"【翻译】{jp_text}\n\n【需求判断】待AI分析\n备注: {notes if notes else '无'}"
    
    def _generate_reply(self, jp_text, notes):
        """生成日语回复"""
        # 使用Kimi AI生成回复
        return "いつもお世話になっております。\n\n[AI生成的日语回复]"


class WebhookHandler(BaseHTTPRequestHandler):
    """HTTP 请求处理器"""
    
    processor = CustomerServiceProcessor()
    
    def do_POST(self):
        """处理 POST 请求"""
        content_length = int(self.headers.get('Content-Length', 0))
        post_data = self.rfile.read(content_length).decode('utf-8')
        
        try:
            data = json.loads(post_data)
            print(f"\n[{datetime.now()}] 收到请求:")
            print(json.dumps(data, ensure_ascii=False, indent=2))
            
            # 提取数据 - 适配飞书 webhook 格式
            record_id = data.get('record_id', '')
            
            # 飞书 webhook 数据在 fields 里
            fields = data.get('fields', data)
            jp_text = fields.get('客户原文', '')
            notes = fields.get('操作员备注', '')
            
            if not jp_text:
                response = {"error": "客户原文为空"}
            else:
                # 处理并更新
                result = self.processor.process_and_update(record_id, jp_text, notes)
                response = result
                
                print(f"处理完成: {result['status']}")
            
            # 返回响应
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
            
        except Exception as e:
            print(f"处理错误: {e}")
            import traceback
            traceback.print_exc()
            self.send_response(500)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode('utf-8'))
    
    def log_message(self, format, *args):
        """自定义日志"""
        print(f"[{datetime.now()}] {format % args}")


def start_server(port=8080):
    """启动服务"""
    server = HTTPServer(('0.0.0.0', port), WebhookHandler)
    print(f"\n=== 飞书客服处理服务已启动 ===")
    print(f"监听端口: {port}")
    print(f"接收地址: http://localhost:{port}/")
    print(f"测试命令: curl -X POST http://localhost:{port}/ -H 'Content-Type: application/json' -d '{{\"客户原文\":\"テスト\",\"record_id\":\"test123\"}}'")
    print("================================\n")
    
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止")
        server.shutdown()


if __name__ == "__main__":
    start_server(8080)