package main

import (
	"encoding/json"
	"log"
	"net/http"
	"os"
	"strings"

	swd "github.com/kirklin/go-swd"
)

type reviewRequest struct {
	Text string `json:"text"`
}

type reviewResponse struct {
	NormalizedText string   `json:"normalized_text"`
	Sensitive      bool     `json:"sensitive"`
	Category       string   `json:"category"`
	Action         string   `json:"action"`
	Hits           []string `json:"hits"`
	Source         string   `json:"source"`
}

func main() {
	detector, err := swd.New()
	if err != nil {
		log.Fatalf("failed to initialize swd detector: %v", err)
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/healthz", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, map[string]string{"status": "ok"})
	})
	mux.HandleFunc("/review/text", func(w http.ResponseWriter, r *http.Request) {
		if r.Method != http.MethodPost {
			writeJSON(w, http.StatusMethodNotAllowed, map[string]string{"error": "method not allowed"})
			return
		}

		var payload reviewRequest
		if err := json.NewDecoder(r.Body).Decode(&payload); err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": "invalid json payload"})
			return
		}

		text := strings.TrimSpace(payload.Text)
		if text == "" {
			writeJSON(w, http.StatusBadRequest, map[string]string{"error": "text is required"})
			return
		}

		result := reviewText(detector, text)
		writeJSON(w, http.StatusOK, result)
	})

	addr := strings.TrimSpace(os.Getenv("SWD_TEXT_SERVICE_ADDR"))
	if addr == "" {
		addr = "127.0.0.1:8091"
	}

	log.Printf("text service listening on http://%s", addr)
	log.Fatal(http.ListenAndServe(addr, mux))
}

func reviewText(detector *swd.SWD, text string) reviewResponse {
	matches := detector.MatchAll(text)
	hits, combined := collectHitsAndCategory(matches)
	primary := pickPrimaryCategory(combined)

	// Directly block high-confidence SWD hits.
	if primary != swd.None && shouldTrustSWD(primary) {
		action := actionFromSWDCategory(primary)
		return reviewResponse{
			NormalizedText: text,
			Sensitive:      action != "pass",
			Category:       normalizeCategory(primary),
			Action:         action,
			Hits:           hits,
			Source:         "swd",
		}
	}

	// For ambiguous SWD hits or clean text, ask SiliconFlow when configured.
	if siliconFlowEnabled() {
		llmResult, err := reviewBySiliconFlow(text)
		if err == nil {
			return reviewResponse{
				NormalizedText: text,
				Sensitive:      llmResult.Action != "pass",
				Category:       llmResult.Category,
				Action:         llmResult.Action,
				Hits:           hits,
				Source:         llmResult.Source,
			}
		}
		log.Printf("siliconflow review failed, fallback to swd: %v", err)
	}

	if primary == swd.None {
		return reviewResponse{
			NormalizedText: text,
			Sensitive:      false,
			Category:       "normal",
			Action:         "pass",
			Hits:           []string{},
			Source:         "fallback",
		}
	}

	action := actionFromSWDCategory(primary)
	return reviewResponse{
		NormalizedText: text,
		Sensitive:      action != "pass",
		Category:       normalizeCategory(primary),
		Action:         action,
		Hits:           hits,
		Source:         "swd-fallback",
	}
}

func collectHitsAndCategory(words []swd.SensitiveWord) ([]string, swd.Category) {
	seen := make(map[string]struct{}, len(words))
	hits := make([]string, 0, len(words))
	var combined swd.Category

	for _, word := range words {
		if _, ok := seen[word.Word]; ok {
			continue
		}
		seen[word.Word] = struct{}{}
		hits = append(hits, word.Word)
		combined |= word.Category
	}

	return hits, combined
}

func pickPrimaryCategory(combined swd.Category) swd.Category {
	priority := []swd.Category{
		swd.Scam,
		swd.Drugs,
		swd.Pornography,
		swd.Violence,
		swd.Profanity,
		swd.Discrimination,
		swd.Political,
		swd.Gambling,
		swd.Custom,
	}

	for _, category := range priority {
		if combined.Contains(category) {
			return category
		}
	}

	return swd.None
}

func normalizeCategory(category swd.Category) string {
	switch {
	case category.Contains(swd.Profanity):
		return "profanity"
	case category.Contains(swd.Scam):
		return "scam"
	case category.Contains(swd.Pornography):
		return "pornography"
	case category.Contains(swd.Political):
		return "political"
	case category.Contains(swd.Violence):
		return "violence"
	case category.Contains(swd.Drugs):
		return "drugs"
	case category.Contains(swd.Discrimination):
		return "discrimination"
	case category.Contains(swd.Gambling):
		return "gambling"
	case category.Contains(swd.Custom):
		return "custom"
	default:
		return "unknown"
	}
}

func actionFromSWDCategory(category swd.Category) string {
	switch {
	case category.Contains(swd.Scam),
		category.Contains(swd.Drugs),
		category.Contains(swd.Pornography),
		category.Contains(swd.Profanity):
		return "block"
	case category.Contains(swd.Violence),
		category.Contains(swd.Discrimination),
		category.Contains(swd.Political),
		category.Contains(swd.Gambling),
		category.Contains(swd.Custom):
		return "review"
	default:
		return "review"
	}
}

func shouldTrustSWD(category swd.Category) bool {
	return category.Contains(swd.Scam) ||
		category.Contains(swd.Drugs) ||
		category.Contains(swd.Pornography) ||
		category.Contains(swd.Profanity)
}

func writeJSON(w http.ResponseWriter, status int, payload any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(payload)
}
