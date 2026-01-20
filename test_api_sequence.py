#!/usr/bin/env python3
"""
LLM API Gateway 接口时序测试脚本

按照正确的顺序测试所有接口，验证系统功能
"""

import json
import time
from typing import Optional

import requests


class APITester:
    """API 测试器"""
    
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.api_key: Optional[str] = None
        self.provider_id: Optional[str] = None
        self.api_key_id: Optional[str] = None
        self.request_id: Optional[str] = None
    
    def print_step(self, step: int, title: str):
        """打印步骤标题"""
        print(f"\n{'='*60}")
        print(f"步骤 {step}: {title}")
        print('='*60)
    
    def print_response(self, response: requests.Response):
        """打印响应信息"""
        print(f"状态码: {response.status_code}")
        try:
            data = response.json()
            print(f"响应: {json.dumps(data, indent=2, ensure_ascii=False)}")
            return data
        except Exception:
            print(f"响应: {response.text}")
            return None
    
    def test_health(self):
        """测试健康检查"""
        self.print_step(1, "健康检查")
        
        response = requests.get(f"{self.base_url}/health")
        self.print_response(response)
        
        assert response.status_code == 200, "健康检查失败"
        print("✅ 健康检查通过")
    
    def test_create_provider_credential(self):
        """测试创建 Provider 凭据"""
        self.print_step(2, "创建 Provider 凭据")
        
        payload = {
            "provider": "onerouter",
            "name": "测试凭据 - OneRouter",
            "credentials": {
                "api_key": "test-onerouter-key-12345"
            }
        }
        
        response = requests.post(
            f"{self.base_url}/api/v1/admin/providers",
            json=payload
        )
        data = self.print_response(response)
        
        assert response.status_code == 201, "创建 Provider 凭据失败"
        assert data is not None, "响应数据为空"
        
        self.provider_id = data.get("id")
        print(f"✅ Provider 凭据创建成功，ID: {self.provider_id}")
    
    def test_list_providers(self):
        """测试列出 Provider 凭据"""
        self.print_step(3, "列出所有 Provider 凭据")
        
        response = requests.get(f"{self.base_url}/api/v1/admin/providers")
        data = self.print_response(response)
        
        assert response.status_code == 200, "列出 Provider 凭据失败"
        assert isinstance(data, list), "响应数据不是列表"
        print(f"✅ 找到 {len(data)} 个 Provider 凭据")
    
    def test_create_api_key(self):
        """测试创建 API Key"""
        self.print_step(4, "创建 API Key")
        
        payload = {
            "name": "测试 API Key",
            "allowed_providers": ["onerouter", "wavespeed"],
            "daily_call_limit": 1000,
            "monthly_call_limit": 30000,
            "daily_token_limit": 100000,
            "monthly_token_limit": 3000000
        }
        
        response = requests.post(
            f"{self.base_url}/api/v1/admin/api-keys",
            json=payload
        )
        data = self.print_response(response)
        
        assert response.status_code == 201, "创建 API Key 失败"
        assert data is not None, "响应数据为空"
        
        self.api_key = data.get("api_key")
        self.api_key_id = data.get("id")
        
        print(f"✅ API Key 创建成功")
        print(f"   ID: {self.api_key_id}")
        print(f"   Key: {self.api_key}")
    
    def test_list_api_keys(self):
        """测试列出 API Keys"""
        self.print_step(5, "列出所有 API Keys")
        
        response = requests.get(f"{self.base_url}/api/v1/admin/api-keys")
        data = self.print_response(response)
        
        assert response.status_code == 200, "列出 API Keys 失败"
        assert isinstance(data, list), "响应数据不是列表"
        print(f"✅ 找到 {len(data)} 个 API Keys")
    
    def test_generate(self):
        """测试统一生成接口"""
        self.print_step(6, "调用统一生成接口")
        
        if not self.api_key:
            print("⚠️  跳过：未创建 API Key")
            return
        
        payload = {
            "provider": "onerouter",
            "model": "gpt-3.5-turbo",
            "prompt": "你好，请用一句话介绍人工智能。",
            "max_tokens": 50,
            "temperature": 0.7
        }
        
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        response = requests.post(
            f"{self.base_url}/api/v1/generate",
            json=payload,
            headers=headers
        )
        data = self.print_response(response)
        
        # 注意：这个接口可能会失败，因为需要真实的 Provider 凭据
        if response.status_code == 200:
            assert data is not None, "响应数据为空"
            self.request_id = data.get("request_id")
            print(f"✅ 生成请求成功，Request ID: {self.request_id}")
        else:
            print(f"⚠️  生成请求失败（可能是 Provider 凭据无效）")
    
    def test_chat_completions(self):
        """测试 OpenAI 兼容接口"""
        self.print_step(7, "调用 OpenAI 兼容接口")
        
        if not self.api_key:
            print("⚠️  跳过：未创建 API Key")
            return
        
        payload = {
            "model": "gpt-3.5-turbo",
            "messages": [
                {"role": "system", "content": "你是一个有帮助的助手。"},
                {"role": "user", "content": "什么是机器学习？用一句话回答。"}
            ],
            "provider": "onerouter",
            "max_tokens": 50,
            "temperature": 0.8
        }
        
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        response = requests.post(
            f"{self.base_url}/api/v1/chat/completions",
            json=payload,
            headers=headers
        )
        data = self.print_response(response)
        
        if response.status_code == 200:
            assert data is not None, "响应数据为空"
            print(f"✅ Chat Completions 请求成功")
        else:
            print(f"⚠️  Chat Completions 请求失败（可能是 Provider 凭据无效）")
    
    def test_get_task_status(self):
        """测试查询任务状态"""
        self.print_step(8, "查询异步任务状态")
        
        if not self.api_key or not self.request_id:
            print("⚠️  跳过：没有可查询的任务")
            return
        
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        response = requests.get(
            f"{self.base_url}/api/v1/tasks/{self.request_id}",
            headers=headers
        )
        data = self.print_response(response)
        
        if response.status_code == 200:
            print(f"✅ 任务状态查询成功")
        else:
            print(f"⚠️  任务状态查询失败")
    
    def test_get_quota(self):
        """测试查询配额状态"""
        self.print_step(9, "查询配额状态")
        
        if not self.api_key:
            print("⚠️  跳过：未创建 API Key")
            return
        
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        response = requests.get(
            f"{self.base_url}/api/v1/usage/quota",
            headers=headers
        )
        data = self.print_response(response)
        
        assert response.status_code == 200, "查询配额失败"
        assert data is not None, "响应数据为空"
        print(f"✅ 配额查询成功")
    
    def test_get_usage_stats(self):
        """测试查询用量统计"""
        self.print_step(10, "查询用量统计")
        
        if not self.api_key:
            print("⚠️  跳过：未创建 API Key")
            return
        
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        # 测试不同的查询参数
        test_cases = [
            ("所有用量", {}),
            ("按 Provider 过滤", {"provider": "onerouter"}),
        ]
        
        for name, params in test_cases:
            print(f"\n测试: {name}")
            response = requests.get(
                f"{self.base_url}/api/v1/usage/stats",
                headers=headers,
                params=params
            )
            data = self.print_response(response)
            
            assert response.status_code == 200, f"查询用量统计失败: {name}"
            assert data is not None, "响应数据为空"
        
        print(f"✅ 用量统计查询成功")
    
    def test_get_usage_records(self):
        """测试查询用量记录"""
        self.print_step(11, "查询用量记录")
        
        if not self.api_key:
            print("⚠️  跳过：未创建 API Key")
            return
        
        headers = {
            "Authorization": f"Bearer {self.api_key}"
        }
        
        params = {
            "limit": 10,
            "offset": 0
        }
        
        response = requests.get(
            f"{self.base_url}/api/v1/usage/records",
            headers=headers,
            params=params
        )
        data = self.print_response(response)
        
        assert response.status_code == 200, "查询用量记录失败"
        assert isinstance(data, list), "响应数据不是列表"
        print(f"✅ 用量记录查询成功，找到 {len(data)} 条记录")
    
    def test_update_api_key(self):
        """测试更新 API Key"""
        self.print_step(12, "更新 API Key")
        
        if not self.api_key_id:
            print("⚠️  跳过：未创建 API Key")
            return
        
        payload = {
            "name": "更新后的测试 API Key",
            "daily_call_limit": 2000
        }
        
        response = requests.put(
            f"{self.base_url}/api/v1/admin/api-keys/{self.api_key_id}",
            json=payload
        )
        data = self.print_response(response)
        
        assert response.status_code == 200, "更新 API Key 失败"
        assert data is not None, "响应数据为空"
        print(f"✅ API Key 更新成功")
    
    def test_update_provider(self):
        """测试更新 Provider 凭据"""
        self.print_step(13, "更新 Provider 凭据")
        
        if not self.provider_id:
            print("⚠️  跳过：未创建 Provider 凭据")
            return
        
        payload = {
            "name": "更新后的测试凭据 - OneRouter"
        }
        
        response = requests.put(
            f"{self.base_url}/api/v1/admin/providers/{self.provider_id}",
            json=payload
        )
        data = self.print_response(response)
        
        assert response.status_code == 200, "更新 Provider 凭据失败"
        assert data is not None, "响应数据为空"
        print(f"✅ Provider 凭据更新成功")
    
    def run_all_tests(self):
        """运行所有测试"""
        print("\n" + "="*60)
        print("LLM API Gateway 接口时序测试")
        print("="*60)
        
        tests = [
            self.test_health,
            self.test_create_provider_credential,
            self.test_list_providers,
            self.test_create_api_key,
            self.test_list_api_keys,
            self.test_generate,
            self.test_chat_completions,
            self.test_get_task_status,
            self.test_get_quota,
            self.test_get_usage_stats,
            self.test_get_usage_records,
            self.test_update_api_key,
            self.test_update_provider,
        ]
        
        passed = 0
        failed = 0
        
        for test in tests:
            try:
                test()
                passed += 1
                time.sleep(0.5)  # 避免请求过快
            except AssertionError as e:
                failed += 1
                print(f"❌ 测试失败: {e}")
            except Exception as e:
                failed += 1
                print(f"❌ 测试异常: {e}")
        
        # 打印总结
        print("\n" + "="*60)
        print("测试总结")
        print("="*60)
        print(f"总计: {len(tests)} 个测试")
        print(f"通过: {passed} 个")
        print(f"失败: {failed} 个")
        print("="*60)


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="LLM API Gateway 接口时序测试")
    parser.add_argument(
        "--base-url",
        default="http://localhost:8000",
        help="API 基础 URL (默认: http://localhost:8000)"
    )
    
    args = parser.parse_args()
    
    tester = APITester(base_url=args.base_url)
    tester.run_all_tests()


if __name__ == "__main__":
    main()
