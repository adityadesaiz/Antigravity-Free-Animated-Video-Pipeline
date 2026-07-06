import asyncio
import time
import yaml
import httpx
import random
import json
import logging
from datetime import datetime
from typing import Dict, List, Tuple, Any, Optional
import zoneinfo

from backend.config import (
    QUOTAS_YAML_PATH,
    GOOGLE_API_KEY,
    ANTHROPIC_API_KEY,
    STAGE_ROUTING,
    IMAGEN_POOL_LIMIT
)
from backend.core.state_store import StateStore

logger = logging.getLogger("ModelRouter")
logger.setLevel(logging.INFO)

class ModelExhaustedError(Exception):
    """Raised when all models in a fallback chain are exhausted or fail."""
    pass

class TokenBucket:
    def __init__(self, rpm: int, tpm: int):
        self.capacity = rpm
        self.tokens = float(rpm)
        self.fill_rate = rpm / 60.0
        self.last_update = time.time()
        self.tpm_limit = tpm
        self.lock = asyncio.Lock()

    async def acquire(self, max_wait: float) -> bool:
        wait_time = 0.0
        async with self.lock:
            now = time.time()
            elapsed = now - self.last_update
            self.last_update = now
            self.tokens = min(self.capacity, self.tokens + elapsed * self.fill_rate)
            
            if self.tokens >= 1.0:
                self.tokens -= 1.0
                return True
            
            wait_time = (1.0 - self.tokens) / self.fill_rate
            if wait_time > max_wait:
                return False
            
            self.tokens = 0.0
            self.last_update = now + wait_time
            
        await asyncio.sleep(wait_time)
        return True

class ModelRouter:
    def __init__(self, state_store: StateStore):
        self.state_store = state_store
        self.quotas = self._load_quotas()
        self.buckets = self._init_buckets()
        self.client = httpx.AsyncClient(timeout=60.0)

    def _load_quotas(self) -> Dict[str, Any]:
        with open(QUOTAS_YAML_PATH, "r") as f:
            return yaml.safe_load(f)

    def _init_buckets(self) -> Dict[str, TokenBucket]:
        buckets = {}
        for model, limits in self.quotas.items():
            buckets[model] = TokenBucket(limits.get("rpm", 5), limits.get("tpm", 250000))
        return buckets

    def get_pacific_date_str(self) -> str:
        tz = zoneinfo.ZoneInfo("America/Los_Angeles")
        return datetime.now(tz).strftime("%Y-%m-%d")

    def get_earliest_reset_time(self) -> str:
        # Midnight Pacific reset
        tz = zoneinfo.ZoneInfo("America/Los_Angeles")
        now = datetime.now(tz)
        from datetime import timedelta
        tomorrow = now + timedelta(days=1)
        reset_dt = datetime(tomorrow.year, tomorrow.month, tomorrow.day, 0, 0, 0, tzinfo=tz)
        return reset_dt.isoformat()

    def check_rpd_exhausted(self, model: str) -> bool:
        if model not in self.quotas:
            return False
        rpd_limit = self.quotas[model].get("rpd", 0)
        date_str = self.get_pacific_date_str()
        current_usage = self.state_store.get_quota_usage(model, date_str)
        return current_usage >= rpd_limit

    def get_remaining_rpd(self, model: str) -> int:
        if model not in self.quotas:
            return 999999
        rpd_limit = self.quotas[model].get("rpd", 0)
        date_str = self.get_pacific_date_str()
        current_usage = self.state_store.get_quota_usage(model, date_str)
        return max(0, rpd_limit - current_usage)

    def get_pooled_imagen_remaining(self) -> int:
        date_str = self.get_pacific_date_str()
        used = self.state_store.get_quota_usage("gemini-2.5-flash-image", date_str)
        return max(0, IMAGEN_POOL_LIMIT - used)

    async def get_live_status(self) -> Dict[str, Any]:
        date_str = self.get_pacific_date_str()
        status = {}
        for model, limits in self.quotas.items():
            used = self.state_store.get_quota_usage(model, date_str)
            status[model] = {
                "used_rpd": used,
                "rpd_limit": limits.get("rpd"),
                "rpm_limit": limits.get("rpm"),
                "remaining_rpd": max(0, limits.get("rpd") - used),
                "is_exhausted": used >= limits.get("rpd")
            }
        status["imagen_pool"] = {
            "used": IMAGEN_POOL_LIMIT - self.get_pooled_imagen_remaining(),
            "limit": IMAGEN_POOL_LIMIT,
            "remaining": self.get_pooled_imagen_remaining()
        }
        status["earliest_reset"] = self.get_earliest_reset_time()
        return status

    # API execution dispatchers
    async def call_text_generation(
        self,
        stage: str,
        prompt: str,
        system_instruction: Optional[str] = None,
        response_schema: Optional[Dict] = None
    ) -> Tuple[str, str]:
        # Form fallback chain
        chain = STAGE_ROUTING.get(stage, []).copy()

        # Skip Google-hosted models entirely when no key is configured, so the
        # chain drops straight to the free keyless providers.
        if not GOOGLE_API_KEY:
            chain = [m for m in chain if not m.startswith(("gemini", "gemma"))]

        # Insert Claude Sonnet at primary position if we have the key
        if stage == "script" and ANTHROPIC_API_KEY:
            chain.insert(0, "claude-sonnet-5")

        last_error = None
        for model in chain:
            if model != "claude-sonnet-5" and self.check_rpd_exhausted(model):
                logger.warning(f"Model {model} is RPD exhausted. Skipping in chain.")
                continue

            # Check TPM
            estimated_tokens = len(prompt) // 4
            if model in self.quotas and estimated_tokens > self.quotas[model].get("tpm", 250000):
                logger.warning(f"Prompt size {estimated_tokens} exceeds model {model} TPM. Skipping.")
                continue

            # Acquire Token Bucket (RPM)
            max_wait = 90.0  # default wait time
            bucket = self.buckets.get(model)
            if bucket:
                acquired = await bucket.acquire(max_wait)
                if not acquired:
                    logger.warning(f"Could not acquire RPM token for {model} within {max_wait}s. Trying next fallback.")
                    continue

            # Call provider
            try:
                content = await self._execute_text_call(model, prompt, system_instruction, response_schema)
                # Success -> Increment RPD
                if model != "claude-sonnet-5":
                    self.state_store.increment_quota(model, self.get_pacific_date_str())
                return content, model
            except Exception as e:
                logger.error(f"Error calling {model}: {e}")
                last_error = e
                # Wait & retry on the same model if HTTP 429
                if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                    # Exponential backoff on same model
                    retry_success = False
                    for attempt in range(3):
                        wait_sec = (2 ** attempt) * 2 + random.uniform(0.1, 0.5)
                        logger.info(f"Retrying {model} in {wait_sec:.2f}s due to rate limit...")
                        await asyncio.sleep(wait_sec)
                        try:
                            content = await self._execute_text_call(model, prompt, system_instruction, response_schema)
                            if model != "claude-sonnet-5":
                                self.state_store.increment_quota(model, self.get_pacific_date_str())
                            return content, model
                        except Exception as retry_e:
                            logger.error(f"Retry {attempt+1} failed: {retry_e}")
                            last_error = retry_e
                    # If retries fail, fallback to next model

        raise ModelExhaustedError(f"All models in chain for stage '{stage}' exhausted or failed. Last error: {last_error}")

    async def call_image_generation(self, prompt: str, scene_idx: int) -> Tuple[bytes, str]:
        # Image routing logic:
        # Google image model only when a key exists and the daily pool remains;
        # Pollinations.ai (free, keyless) covers everything else.
        if GOOGLE_API_KEY and self.get_pooled_imagen_remaining() > 0:
            for model in STAGE_ROUTING.get("image", []):
                if self.check_rpd_exhausted(model):
                    logger.warning(f"Image model {model} RPD exhausted. Skipping.")
                    continue

                bucket = self.buckets.get(model)
                if bucket:
                    await bucket.acquire(300.0)

                try:
                    image_bytes = await self._execute_gemini_image_call(model, prompt)
                    self.state_store.increment_quota(model, self.get_pacific_date_str())
                    return image_bytes, model
                except Exception as e:
                    logger.error(f"Error calling image model {model}: {e}")
        elif GOOGLE_API_KEY:
            logger.info(f"Google image daily pool ({IMAGEN_POOL_LIMIT}) reached. Routing to Pollinations.ai overflow.")

        try:
            return await self._execute_pollinations_call(prompt), "pollinations"
        except Exception as pol_e:
            raise ModelExhaustedError(f"All image providers failed for image stage. Last error: {pol_e}")

    # Provider implementations
    async def _execute_text_call(
        self,
        model: str,
        prompt: str,
        system_instruction: Optional[str] = None,
        response_schema: Optional[Dict] = None
    ) -> str:
        if model == "claude-sonnet-5":
            # Claude REST Call
            headers = {
                "x-api-key": ANTHROPIC_API_KEY,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json"
            }
            payload = {
                "model": "claude-sonnet-5",
                "max_tokens": 4000,
                "messages": [{"role": "user", "content": prompt}]
            }
            if system_instruction:
                payload["system"] = system_instruction

            resp = await self.client.post("https://api.anthropic.com/v1/messages", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
            return data["content"][0]["text"]

        elif model == "pollinations-text":
            return await self._execute_pollinations_text_call(prompt, system_instruction, response_schema)

        else:
            # Gemini / Gemma REST Call
            if not GOOGLE_API_KEY:
                raise ValueError("GOOGLE_API_KEY environment variable is not set.")

            # Map the exact model name or path
            model_id = model
            # Support search grounding tool on specific models
            is_grounded = model in ["gemini-2.5-flash", "gemini-2.5-flash-lite"]

            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={GOOGLE_API_KEY}"

            # Gemma models don't support systemInstruction or JSON schema mode;
            # fold everything into the user prompt instead.
            is_gemma = model.startswith("gemma")
            effective_prompt = prompt
            if is_gemma:
                if system_instruction:
                    effective_prompt = f"{system_instruction}\n\n{prompt}"
                if response_schema:
                    effective_prompt += (
                        "\n\nRespond ONLY with valid JSON matching this schema, no markdown fences:\n"
                        + json.dumps(response_schema)
                    )

            contents = [{"parts": [{"text": effective_prompt}]}]
            payload: Dict[str, Any] = {"contents": contents}

            if system_instruction and not is_gemma:
                payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

            generation_config: Dict[str, Any] = {}
            if response_schema and not is_gemma:
                generation_config["responseMimeType"] = "application/json"
                generation_config["responseSchema"] = response_schema

            if generation_config:
                payload["generationConfig"] = generation_config

            if is_grounded:
                payload["tools"] = [{"googleSearch": {}}]

            resp = await self.client.post(url, json=payload, headers={"Content-Type": "application/json"})
            resp.raise_for_status()
            res_json = resp.json()
            
            try:
                text_content = res_json["candidates"][0]["content"]["parts"][0]["text"]
                return text_content
            except (KeyError, IndexError) as parse_err:
                # Handle edge cases where search grounding or other factors alter output structure
                raise ValueError(f"Failed to parse text from Gemini response: {parse_err}. Response: {res_json}")

    async def _execute_gemini_image_call(self, model: str, prompt: str) -> bytes:
        # Uses the Gemini image-generation model (free tier), unlike the
        # Imagen :predict endpoint which requires a billed account.
        if not GOOGLE_API_KEY:
            raise ValueError("GOOGLE_API_KEY environment variable is not set.")

        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GOOGLE_API_KEY}"

        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["TEXT", "IMAGE"],
                "imageConfig": {"aspectRatio": "9:16"}
            }
        }

        resp = await self.client.post(url, json=payload, headers={"Content-Type": "application/json"})
        resp.raise_for_status()
        res_json = resp.json()

        try:
            parts = res_json["candidates"][0]["content"]["parts"]
            for part in parts:
                inline = part.get("inlineData")
                if inline and inline.get("data"):
                    import base64
                    return base64.b64decode(inline["data"])
            raise KeyError("no inlineData image part in response")
        except (KeyError, IndexError) as parse_err:
            raise ValueError(f"Failed to parse image from Gemini response: {parse_err}. Response: {res_json}")

    async def _execute_pollinations_text_call(
        self,
        prompt: str,
        system_instruction: Optional[str] = None,
        response_schema: Optional[Dict] = None
    ) -> str:
        # Free keyless OpenAI-compatible endpoint at text.pollinations.ai
        system_text = system_instruction or ""
        if response_schema:
            system_text += (
                "\n\nRespond ONLY with valid JSON matching this schema, no markdown fences:\n"
                + json.dumps(response_schema)
            )

        payload: Dict[str, Any] = {
            # openai-fast: the default "openai" model does long reasoning and
            # regularly exceeds the 60s anonymous gateway timeout
            "model": "openai-fast",
            "messages": [
                {"role": "system", "content": system_text},
                {"role": "user", "content": prompt}
            ],
            "seed": random.randint(0, 100000)
        }
        if response_schema:
            payload["response_format"] = {"type": "json_object"}

        import urllib.parse
        last_err = None
        for attempt in range(5):
            try:
                if attempt in (2, 4):
                    # Alternate route: the simple GET endpoint returns the
                    # completion as raw text and often succeeds when the
                    # OpenAI-compatible POST endpoint is overloaded
                    url = (
                        f"https://text.pollinations.ai/{urllib.parse.quote(prompt[:6000], safe='')}"
                        f"?model=openai-fast&seed={random.randint(0, 100000)}"
                        f"&system={urllib.parse.quote(system_text[:4000], safe='')}"
                    )
                    if response_schema:
                        url += "&json=true"
                    resp = await self.client.get(url, timeout=90.0)
                    resp.raise_for_status()
                    text = resp.text
                    # This endpoint sometimes returns the full message object
                    # (role/reasoning/tool_calls) instead of just the content
                    try:
                        obj = json.loads(text)
                        if isinstance(obj, dict) and obj.get("role"):
                            content = obj.get("content")
                            if not content:
                                raise ValueError(f"Pollinations GET returned message with no content: {text[:200]}")
                            return content
                    except json.JSONDecodeError:
                        pass
                    return text
                else:
                    # response_format is a best-effort hint; drop it on later
                    # attempts in case the endpoint rejects the parameter
                    if attempt >= 2:
                        payload.pop("response_format", None)
                    resp = await self.client.post(
                        "https://text.pollinations.ai/openai",
                        json=payload,
                        headers={"Content-Type": "application/json"},
                        timeout=90.0
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    choices = data.get("choices") or []
                    content = (choices[0].get("message") or {}).get("content") if choices else None
                    if not content:
                        raise ValueError(f"Pollinations returned no content. Body: {str(data)[:300]}")
                    return content
            except Exception as e:
                last_err = e
                # Anonymous tier needs generous spacing between requests
                backoff = 6.0 * (2 ** attempt) + random.uniform(0.5, 2.0)
                logger.warning(f"Pollinations text attempt {attempt + 1}/5 failed: {e}. Retrying in {backoff:.1f}s")
                await asyncio.sleep(backoff)
        raise last_err

    async def _execute_pollinations_call(self, prompt: str) -> bytes:
        import urllib.parse
        last_err = None
        
        # Alternative subdomains and parameter variations to load-balance requests
        url_templates = [
            "https://image.pollinations.ai/prompt/{prompt}?width=1080&height=1920&nologo=true&seed={seed}&nofeed=true",
            "https://image.pollinations.ai/prompt/{prompt}?width=1080&height=1920&nologo=true&seed={seed}",
            "https://image.pollinations.ai/prompt/{prompt}?width=1080&height=1920&seed={seed}",
            "https://image.pollinations.ai/prompt/{prompt}?seed={seed}"
        ]

        # Up to 8 attempts with exponential backoff to handle server-side rate limits/load
        for attempt in range(8):
            try:
                seed = random.randint(0, 100000)
                
                # Progressively simplify/truncate prompt on later retries to make request lighter
                max_len = 250 if attempt < 3 else (150 if attempt < 6 else 80)
                clean_prompt = prompt.replace("\n", " ").strip()
                short_prompt = clean_prompt[:max_len]
                encoded_prompt = urllib.parse.quote(short_prompt)
                
                template = url_templates[attempt % len(url_templates)]
                url = template.format(prompt=encoded_prompt, seed=seed)
                
                logger.info(f"Calling Pollinations (Attempt {attempt + 1}/8) | Max prompt len: {max_len}")
                
                # Fresh footprint headers
                headers = {
                    "User-Agent": f"Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/12{random.randint(0,9)}.0.0.0 Safari/537.3",
                    "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8"
                }
                
                resp = await self.client.get(url, headers=headers, timeout=60.0)
                resp.raise_for_status()
                return resp.content
            except Exception as e:
                logger.warning(f"Pollinations mirror attempt {attempt + 1}/8 failed: {e}")
                last_err = e
                # Faster backoff: 1s, 2s, 3s, 5s, 8s (max 10s)
                backoff = min(10.0, (1.5 ** attempt) + random.uniform(0.5, 1.5))
                logger.info(f"Backing off for {backoff:.2f}s before retry...")
                await asyncio.sleep(backoff)
        
        raise last_err




    async def call_gemini_tts(self, text: str, model: str, voice_name: str = "Puck") -> bytes:
        if not GOOGLE_API_KEY:
            raise ValueError("GOOGLE_API_KEY environment variable is not set.")

        # Default voice name Puck
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GOOGLE_API_KEY}"
        
        payload = {
            "contents": [
                {
                    "parts": [
                        {
                            "text": text
                        }
                    ]
                }
            ],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {
                        "prebuiltVoiceConfig": {
                            "voiceName": voice_name
                        }
                    }
                }
            }
        }
        
        resp = await self.client.post(url, json=payload, headers={"Content-Type": "application/json"})
        resp.raise_for_status()
        res_json = resp.json()
        
        try:
            inline_data = res_json["candidates"][0]["content"]["parts"][0]["inlineData"]
            import base64
            return base64.b64decode(inline_data["data"])
        except (KeyError, IndexError) as parse_err:
            raise ValueError(f"Failed to parse speech audio from Gemini response: {parse_err}. Response: {res_json}")
