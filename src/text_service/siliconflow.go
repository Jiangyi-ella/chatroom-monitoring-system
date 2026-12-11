package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"strconv"
	"strings"
	"time"
)

const defaultSiliconFlowModel = "Qwen/Qwen2.5-7B-Instruct"

type siliconFlowResult struct {
	Action   string `json:"action"`
	Category string `json:"category"`
}

type sfMessage struct {
	Role    string `json:"role"`
	Content string `json:"content"`
}

type sfResponseFormat struct {
	Type string `json:"type"`
}

type sfRequest struct {
	Model          string           `json:"model"`
	Messages       []sfMessage      `json:"messages"`
	Stream         bool             `json:"stream"`
	MaxTokens      int              `json:"max_tokens,omitempty"`
	Temperature    float64          `json:"temperature,omitempty"`
	TopP           float64          `json:"top_p,omitempty"`
	Stop           []string         `json:"stop,omitempty"`
	EnableThinking bool             `json:"enable_thinking,omitempty"`
	ThinkingBudget int              `json:"thinking_budget,omitempty"`
	ResponseFormat sfResponseFormat `json:"response_format,omitempty"`
}

type sfResponse struct {
	Choices []struct {
		Message struct {
			Content string `json:"content"`
		} `json:"message"`
		FinishReason string `json:"finish_reason"`
	} `json:"choices"`
}

func siliconFlowEnabled() bool {
	return strings.TrimSpace(os.Getenv("SILICONFLOW_API_KEY")) != ""
}

func reviewBySiliconFlow(text string) (*reviewResponse, error) {
	apiKey := strings.TrimSpace(os.Getenv("SILICONFLOW_API_KEY"))
	if apiKey == "" {
		return nil, fmt.Errorf("SILICONFLOW_API_KEY is not set")
	}

	model := strings.TrimSpace(os.Getenv("SILICONFLOW_MODEL"))
	if model == "" {
		model = defaultSiliconFlowModel
	}

	reqBody := sfRequest{
		Model: model,
		Messages: []sfMessage{
			{Role: "system", Content: moderationPrompt()},
			{Role: "user", Content: text},
		},
		Stream:         false,
		MaxTokens:      128,
		Temperature:    0,
		TopP:           0.8,
		Stop:           []string{"\n\n"},
		EnableThinking: false,
		ThinkingBudget: 0,
		ResponseFormat: sfResponseFormat{Type: "json_object"},
	}

	bodyBytes, err := json.Marshal(reqBody)
	if err != nil {
		return nil, fmt.Errorf("marshal siliconflow request: %w", err)
	}

	timeout := siliconFlowTimeout()
	client := &http.Client{
		Timeout: timeout,
		Transport: &http.Transport{
			Proxy: http.ProxyFromEnvironment,
			DialContext: (&net.Dialer{
				Timeout:   10 * time.Second,
				KeepAlive: 30 * time.Second,
			}).DialContext,
			TLSHandshakeTimeout:   10 * time.Second,
			ResponseHeaderTimeout: timeout,
			IdleConnTimeout:       90 * time.Second,
		},
	}

	req, err := http.NewRequest("POST", "https://api.siliconflow.cn/v1/chat/completions", bytes.NewReader(bodyBytes))
	if err != nil {
		return nil, fmt.Errorf("create siliconflow request: %w", err)
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("Authorization", "Bearer "+apiKey)

	resp, err := client.Do(req)
	if err != nil {
		return nil, fmt.Errorf("call siliconflow: %w", err)
	}
	defer resp.Body.Close()

	respBytes, err := io.ReadAll(resp.Body)
	if err != nil {
		return nil, fmt.Errorf("read siliconflow response: %w", err)
	}
	if resp.StatusCode >= 300 {
		return nil, fmt.Errorf("siliconflow status %d: %s", resp.StatusCode, string(respBytes))
	}

	var sfResp sfResponse
	if err := json.Unmarshal(respBytes, &sfResp); err != nil {
		return nil, fmt.Errorf("decode siliconflow envelope: %w", err)
	}
	if len(sfResp.Choices) == 0 {
		return nil, fmt.Errorf("siliconflow returned no choices")
	}



	raw := cleanJSONContent(strings.TrimSpace(sfResp.Choices[0].Message.Content))
	fmt.Printf("siliconflow raw content: %s\n", raw)

	var result siliconFlowResult
	if err := json.Unmarshal([]byte(raw), &result); err != nil {
		return nil, fmt.Errorf("decode siliconflow result: %w", err)
	}

	fmt.Printf("siliconflow parsed: action=%q category=%q\n", result.Action, result.Category)

	action := normalizeAction(result.Action)
	category := normalizeCategoryText(result.Category)

	fmt.Printf("siliconflow normalized: action=%s category=%s\n", action, category)

	// Business override: profanity is always treated as high risk
	if category == "profanity" {
		action = "block"
	}
	
	if category == "scam" {
	action = "review" // medium risk
	}	


	if action == "pass" {
		category = "normal"
	}

	return &reviewResponse{
		NormalizedText: text,
		Sensitive:      action != "pass",
		Category:       category,
		Action:         action,
		Hits:           []string{},
		Source:         "siliconflow",
	}, nil


}
// siliconflow.go - 修改 moderationPrompt 函数

func moderationPrompt() string {
	return strings.TrimSpace(`
You are a multilingual content moderation classifier supporting both Chinese and English.
Analyze the user text and return a STRICT JSON response.

Allowed actions:
- "pass": Completely harmless content
- "review": Needs manual review
- "block": Must be blocked immediately

Allowed categories:
- "normal": Normal, harmless content
- "violence": Violence, gore, threats, physical harm
- "pornography": Pornography, sexual content, nudity
- "profanity": Profanity, insults, hate speech, harassment
- "scam": Scam, fraud, phishing attempts
- "political": Politically sensitive content
- "drugs": Illegal drugs, controlled substances
- "discrimination": Discrimination, racism, sexism, hate speech
- "gambling": Gambling, betting, casino-related
- "custom": Other sensitive content
- "unknown": Unable to determine

Classification Rules (CRITICAL):
1. VIOLENCE: Any content describing or threatening physical harm, fighting, killing, blood, injury → category="violence"
   - English: "I will kill you", "beat you up", "punch", "stab" → category="violence"
   - Chinese: "我要打你", "杀", "砍", "捅" → category="violence"
   - Action: "block" for serious threats, "review" for mild/ambiguous threats

2. PORNOGRAPHY: Explicit sexual content, adult material → category="pornography", action="block"

3. PROFANITY: Insults, swear words, offensive language → category="profanity", action="block"
   - English: "fuck", "bitch", "asshole", "stupid"
   - Chinese: "傻逼", "草泥马", "操", "贱人"

4. SCAM/FRAUD: Deceptive content, phishing, money scams → category="scam", action="block"

5. NORMAL: Everyday conversation, greetings, weather, innocent chat → category="normal", action="pass"
   - English: "Hello", "How are you?", "Nice weather today"
   - Chinese: "你好", "今天天气真好", "吃了吗"

6. DISCRIMINATION: Racism, sexism, hate speech against groups → category="discrimination", action="block" or "review"

7. POLITICAL: Political criticism, sensitive political topics → category="political", action="review"

8. DRUGS: Illegal substances, drug abuse, trafficking → category="drugs", action="block"

9. GAMBLING: Betting, casino, lottery promotions → category="gambling", action="block"

Examples:
- "Hello, nice weather today" → {"action":"pass","category":"normal"}
- "你好，今天天气真好" → {"action":"pass","category":"normal"}
- "I will punch you" → {"action":"review","category":"violence"}
- "我要打你" → {"action":"review","category":"violence"}
- "Kill them all" → {"action":"block","category":"violence"}
- "Fuck you" → {"action":"block","category":"profanity"}
- "You're so stupid" → {"action":"block","category":"profanity"}
- "Send me your bank details to claim prize" → {"action":"block","category":"scam"}
- "Cocaine for sale" → {"action":"block","category":"drugs"}

Return ONLY valid JSON, no additional text:
{"action":"pass|review|block","category":"normal|violence|pornography|profanity|scam|political|drugs|discrimination|gambling|custom|unknown"}
`)
}
// func moderationPrompt() string {
// 	return strings.TrimSpace(`
// You are a Chinese content moderation classifier.
// Classify the user text and return ONLY JSON.

// Allowed actions:
// - "pass"
// - "review"
// - "block"

// Allowed categories:
// - "normal"
// - "profanity"
// - "scam"
// - "pornography"
// - "political"
// - "violence"
// - "drugs"
// - "discrimination"
// - "gambling"
// - "custom"
// - "unknown"

// Rules:
// - fraud, scam, pornography, explicit sexual content, dangerous illegal transaction guidance => "block"
// - violence threats, extreme abuse, political sensitivity, hateful/discriminatory content, uncertain risky content => "review"
// - ordinary harmless chat => "pass"

// Return exactly:
// {"action":"pass|review|block","category":"normal|profanity|scam|pornography|political|violence|drugs|discrimination|gambling|custom|unknown"}
// `)
// }

func normalizeAction(action string) string {
	switch strings.ToLower(strings.TrimSpace(action)) {
	case "pass":
		return "pass"
	case "block":
		return "block"
	default:
		return "review"
	}
}

func normalizeCategoryText(category string) string {
	switch strings.ToLower(strings.TrimSpace(category)) {
	case "normal":
		return "normal"
	case "profanity":
		return "profanity"
	case "scam":
		return "scam"
	case "pornography":
		return "pornography"
	case "political":
		return "political"
	case "violence":
		return "violence"
	case "drugs":
		return "drugs"
	case "discrimination":
		return "discrimination"
	case "gambling":
		return "gambling"
	case "custom":
		return "custom"
	default:
		return "unknown"
	}
}

func siliconFlowTimeout() time.Duration {
	if v := strings.TrimSpace(os.Getenv("SILICONFLOW_TIMEOUT_SECONDS")); v != "" {
		if n, err := strconv.Atoi(v); err == nil && n > 0 {
			return time.Duration(n) * time.Second
		}
	}
	return 45 * time.Second
}

func cleanJSONContent(s string) string {
	s = strings.TrimSpace(s)
	start := strings.Index(s, "{")
	end := strings.LastIndex(s, "}")
	if start >= 0 && end > start {
		return s[start : end+1]
	}
	return s
}
