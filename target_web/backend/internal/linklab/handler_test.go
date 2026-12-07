package linklab

import (
	"encoding/json"
	"net/http/httptest"
	"strconv"
	"strings"
	"testing"
)

// 实际 HTTP 响应验证：错误状态、输入拒绝和跳转目标必须对扫描器可见。
func TestLabHTTP(t *testing.T) {
	// 通过宿主机 IP 和默认主域名访问同一组样例。
	h, err := NewHandler(Config{HostIP: "192.168.5.30"})
	if err != nil {
		t.Fatal(err)
	}
	defer h.Close()
	tests := []struct {
		name, method, path, body, contentType, origin string
		status                                        int
		contains                                      string
	}{
		{"query", "GET", "/lab/rest?name=Alice", "", "", "", 200, "Alice"},
		{"submit", "POST", "/lab/rest", `{"name":"林","message":"你好"}`, "application/json", "", 200, "你好"},
		{"json-type", "POST", "/lab/rest", `{}`, "text/plain", "", 415, "error"},
		{"json-invalid", "POST", "/lab/rest", `{"name":`, "application/json", "", 400, "error"},
		{"json-extra", "POST", "/lab/rest", `{"url":"http://other.test"}`, "application/json", "", 400, "error"},
		{"json-trailing", "POST", "/lab/rest", `{} {}`, "application/json", "", 400, "error"},
		{"too-large", "POST", "/lab/rest", `{"message":"` + strings.Repeat("x", 17000) + `"}`, "application/json", "", 413, "error"},
		{"form", "POST", "/lab/form", "name=Alice&message=hello", "application/x-www-form-urlencoded", "", 200, "Alice"},
		{"form-get", "GET", "/lab/form?name=Alice&message=hello", "", "", "", 200, "hello"},
		{"form-empty", "POST", "/lab/form", "name=&message=hello", "application/x-www-form-urlencoded", "", 400, "error"},
		{"missing", "GET", "/lab/status/404", "", "", "", 404, "预置"},
		{"gone", "GET", "/lab/status/410", "", "", "", 410, "预置"},
		{"unknown", "GET", "/lab/unknown", "", "", "", 404, "error"},
		{"wrong-method", "DELETE", "/lab/rest", "", "", "", 405, "error"},
		{"bad-origin", "GET", "/lab/rest", "", "", "https://attacker.test", 403, "error"},
		{"origin-null", "GET", "/lab/rest", "", "", "null", 403, "error"},
		// 恢复 HTTP 后仍拒绝容器端口及协议、端口错配，CORS 不使用宽泛通配。
		{"allowed-origin-https", "GET", "/lab/rest", "", "", "https://192.168.5.30:38443", 200, "target_web"},
		{"allowed-origin-http", "GET", "/lab/rest", "", "", "http://192.168.5.30:38080", 200, "target_web"},
		{"allowed-origin-domain-http", "GET", "/lab/rest", "", "", "http://www.tools-tw-main.com:38080", 200, "target_web"},
		{"internal-port", "GET", "/lab/rest", "", "", "http://192.168.5.30:8080", 403, "error"},
		{"mismatched-port", "GET", "/lab/rest", "", "", "https://192.168.5.30:38080", 403, "error"},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			r := httptest.NewRequest(tc.method, tc.path, strings.NewReader(tc.body))
			r.Header.Set("Content-Type", tc.contentType)
			r.Header.Set("Origin", tc.origin)
			w := httptest.NewRecorder()
			h.ServeHTTP(w, r)
			if w.Code != tc.status || !strings.Contains(w.Body.String(), tc.contains) {
				t.Fatalf("got %d %s", w.Code, w.Body.String())
			}
			if tc.status == 403 && w.Header().Get("Access-Control-Allow-Origin") != "" {
				t.Fatal("unapproved origin allowed")
			}
			if strings.HasPrefix(tc.name, "allowed-origin-") && w.Header().Get("Access-Control-Allow-Origin") != tc.origin {
				t.Fatal("CORS missing")
			}
		})
	}
}

func TestLabRedirectAndPreflight(t *testing.T) {
	h, err := NewHandler(Config{})
	if err != nil {
		t.Fatal(err)
	}
	defer h.Close()
	// 兼容带旧编号的入口请求，Location 始终使用该状态码的独立页面。
	for _, status := range []int{301, 302, 303, 307, 308} {
		code := strconv.Itoa(status)
		path := "/lab/redirect/" + code + "/external/ok?case=legacy&url=https://attacker.test"
		w := httptest.NewRecorder()
		h.ServeHTTP(w, httptest.NewRequest("GET", path, nil))
		want := "https://www.tools-tw-links.com:38443/fixtures/redirects/" + code + ".html"
		if w.Code != status || w.Header().Get("Location") != want {
			t.Fatalf("%d 跳转返回 %d，Location 为 %q，预期为 %q", status, w.Code, w.Header().Get("Location"), want)
		}
	}
	r := httptest.NewRequest("OPTIONS", "/lab/rest", nil)
	// HTTP 入口同样需要支持浏览器的跨域预检。
	r.Header.Set("Origin", "http://localhost:38080")
	r.Header.Set("Access-Control-Request-Method", "POST")
	r.Header.Set("Access-Control-Request-Headers", "content-type")
	w := httptest.NewRecorder()
	h.ServeHTTP(w, r)
	if w.Code != 204 || w.Header().Get("Access-Control-Allow-Origin") != "http://localhost:38080" {
		t.Fatalf("preflight %d %v", w.Code, w.Header())
	}
	r.Header.Set("Access-Control-Request-Method", "DELETE")
	w = httptest.NewRecorder()
	h.ServeHTTP(w, r)
	if w.Code != 405 {
		t.Fatalf("invalid preflight %d", w.Code)
	}
	for _, path := range []string{"/lab/rest", "/lab/status/410"} {
		w = httptest.NewRecorder()
		h.ServeHTTP(w, httptest.NewRequest("HEAD", path, nil))
		if w.Body.Len() != 0 {
			t.Fatal("HEAD wrote body")
		}
	}
}

func TestLabReturnedInput(t *testing.T) {
	h, err := NewHandler(Config{})
	if err != nil {
		t.Fatal(err)
	}
	defer h.Close()
	w := httptest.NewRecorder()
	h.ServeHTTP(w, httptest.NewRequest("GET", "/lab/rest?name=%3Cscript%3E", nil))
	var body struct {
		Input struct {
			Name string `json:"name"`
		} `json:"input"`
	}
	if json.Unmarshal(w.Body.Bytes(), &body) != nil || body.Input.Name != "<script>" {
		t.Fatalf("actual input lost: %s", w.Body.String())
	}
}

// 两个角色的来源均可预检，从主域发起的站外跳转固定落在外链测试域名上。
func TestLabSiteDomains(t *testing.T) {
	h, err := NewHandler(Config{
		MainHost:  " site.lab.test ",
		LinksHost: "\tassets.lab.test ",
	})
	if err != nil {
		t.Fatal(err)
	}
	defer h.Close()
	for _, tc := range []struct {
		origin string
		status int
	}{
		{"http://site.lab.test:38080", 204},
		{"https://site.lab.test:38443", 204},
		{"http://assets.lab.test:38080", 204},
		{"https://assets.lab.test:38443", 204},
		{"https://www.tools-tw-main.com:38443", 403},
		{"https://www.tools-tw-links.com:38443", 403},
		{"https://other.lab.test:38443", 403},
		{"https://assets.lab.test:38080", 403},
		{"http://assets.lab.test:8080", 403},
		{"https://assets.lab.test", 403},
		{"null", 403},
	} {
		t.Run(tc.origin, func(t *testing.T) {
			r := httptest.NewRequest("OPTIONS", "/lab/rest", nil)
			r.Header.Set("Origin", tc.origin)
			r.Header.Set("Access-Control-Request-Method", "POST")
			r.Header.Set("Access-Control-Request-Headers", "content-type")
			w := httptest.NewRecorder()
			h.ServeHTTP(w, r)
			if w.Code != tc.status {
				t.Fatalf("来源 %q 返回 %d，预期 %d", tc.origin, w.Code, tc.status)
			}
			allowed := w.Header().Get("Access-Control-Allow-Origin")
			if (tc.status == 204 && allowed != tc.origin) || (tc.status == 403 && allowed != "") {
				t.Fatalf("来源响应头不符合白名单：%q", allowed)
			}
		})
	}
	for scope, target := range map[string]string{
		"internal": "/fixtures/redirects/302.html",
		"external": "https://assets.lab.test:38443/fixtures/redirects/302.html",
	} {
		r := httptest.NewRequest("GET", "/lab/redirect/302/"+scope+"/ok", nil)
		r.Header.Set("Origin", "https://site.lab.test:38443")
		w := httptest.NewRecorder()
		h.ServeHTTP(w, r)
		if w.Code != 302 || w.Header().Get("Location") != target {
			t.Fatalf("%s 跳转目标错误：%d %v", scope, w.Code, w.Header())
		}
	}
}

// 两个角色各接收一个 DNS 名称，去除两端空白后仍须属于不同域名。
func TestLabDomainValidation(t *testing.T) {
	for _, value := range []string{
		" ", "site.lab.test,assets.lab.test", "https://site.lab.test", "site.lab.test:38443",
		"*.lab.test", "localhost", "127.0.0.1", "999.1.1.1", "site.lab.test/path",
		"UPPER.lab.test", "site..lab.test", "site.lab.test.", "site.lab.test\n", "site.lab.test;",
		strings.Repeat("a", 64) + ".test", strings.Repeat(strings.Repeat("a", 63)+".", 4) + "test",
	} {
		t.Run(value, func(t *testing.T) {
			for _, config := range []Config{{MainHost: value}, {LinksHost: value}} {
				if h, err := NewHandler(config); err == nil {
					h.Close()
					t.Fatalf("接受了非法域名：%+v", config)
				}
			}
		})
	}
	if h, err := NewHandler(Config{MainHost: " same.lab.test", LinksHost: "same.lab.test\t"}); err == nil {
		h.Close()
		t.Fatal("接受了相同的主域名和外链测试域名")
	}
}

// 仅指定一个角色时，另一个角色仍使用自己的默认值。
func TestLabDomainDefaults(t *testing.T) {
	for _, tc := range []struct {
		config Config
		main   string
		links  string
	}{
		{Config{}, "www.tools-tw-main.com", "www.tools-tw-links.com"},
		{Config{MainHost: "site.lab.test"}, "site.lab.test", "www.tools-tw-links.com"},
		{Config{LinksHost: "assets.lab.test"}, "www.tools-tw-main.com", "assets.lab.test"},
	} {
		h, err := NewHandler(tc.config)
		if err != nil {
			t.Fatal(err)
		}
		w := httptest.NewRecorder()
		h.ServeHTTP(w, httptest.NewRequest("GET", "/lab/redirect/302/external/ok", nil))
		defer h.Close()
		if w.Header().Get("Location") != "https://"+tc.links+":38443/fixtures/redirects/302.html" {
			t.Fatalf("外链测试域名未生效：%v", w.Header())
		}
		for _, host := range []string{tc.main, tc.links} {
			for _, origin := range []string{"http://" + host + ":38080", "https://" + host + ":38443"} {
				r := httptest.NewRequest("GET", "/lab/rest", nil)
				r.Header.Set("Origin", origin)
				w := httptest.NewRecorder()
				h.ServeHTTP(w, r)
				if w.Code != 200 || w.Header().Get("Access-Control-Allow-Origin") != origin {
					t.Fatalf("配置域名来源未生效：%s，状态 %d", origin, w.Code)
				}
			}
		}
	}
}
