P=$(systemctl show -p MainPID --value live-ai@chiara)
tr '\0' '\n' < /proc/$P/environ | grep -E '^ANTHROPIC_API_KEY=' | awk '{print "env key length:", length($0)-18}'
grep -E 'ANTHROPIC_API_KEY' /opt/reddit-alerts/env | sed -E 's#=.{0,}#=<hidden>#'
K=$(tr '\0' '\n' < /proc/$P/environ | grep -E '^ANTHROPIC_API_KEY=' | cut -d= -f2- | tr -d '"')
curl -s -o /tmp/r.json -w "http %{http_code}\n" https://api.anthropic.com/v1/messages -H "x-api-key: $K" -H "anthropic-version: 2023-06-01" -H "content-type: application/json" -d '{"model":"claude-haiku-5-5","max_tokens":20,"messages":[{"role":"user","content":"hi"}]}'
head -c 300 /tmp/r.json; echo
