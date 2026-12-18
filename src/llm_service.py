
import dashscope

from src.config import (
    DASHSCOPE_API_KEY,
    LLM_MODEL
)


class LLMService:

    def __init__(self):

        if not DASHSCOPE_API_KEY:
            raise ValueError("未配置百炼API Key")

        dashscope.api_key = DASHSCOPE_API_KEY

        self.model = LLM_MODEL

    def generate(
        self,
        system_prompt,
        user_prompt,
        temperature=0.2
    ):

        messages = [
            {
                "role": "system",
                "content": system_prompt
            },
            {
                "role": "user",
                "content": user_prompt
            }
        ]

        response = dashscope.Generation.call(
            model=self.model,
            messages=messages,
            result_format="message",
            temperature=temperature,
            max_tokens=3000,
            request_timeout=45
        )

        if response.status_code != 200:

            raise RuntimeError(
                f"LLM调用失败："
                f"{response.code} "
                f"{response.message}"
            )

        answer = (
            response.output["choices"][0]
            ["message"]["content"]
        )

        return answer
