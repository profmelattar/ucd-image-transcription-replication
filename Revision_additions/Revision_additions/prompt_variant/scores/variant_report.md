# Prompt variant v1.0+M vs frozen v1.0

Difference = v1.0+M minus v1.0, F1 pooled over 3 runs. CI = paired diagram bootstrap; p = paired sign-flip permutation, Holm over the 3 models.

## 78 diagrams, strict

| Model | micro v1.0 | micro v1.0+M | diff [95% CI] | p (Holm) | macro v1.0 | macro v1.0+M | diff [95% CI] | p (Holm) |
|---|---|---|---|---|---|---|---|---|
| Claude | 0.963 | 0.961 | -0.002 [-0.005, +0.001] | 0.744 | 0.930 | 0.925 | -0.005 [-0.012, +0.001] | 0.573 |
| ChatGPT | 0.959 | 0.962 | +0.003 [-0.002, +0.009] | 0.744 | 0.896 | 0.905 | +0.009 [-0.007, +0.075] | 0.689 |
| Gemini | 0.952 | 0.956 | +0.004 [-0.003, +0.010] | 0.744 | 0.908 | 0.902 | -0.006 [-0.096, +0.022] | 0.689 |

## 78 diagrams, lenient

| Model | micro v1.0 | micro v1.0+M | diff [95% CI] | p (Holm) | macro v1.0 | macro v1.0+M | diff [95% CI] | p (Holm) |
|---|---|---|---|---|---|---|---|---|
| Claude | 0.989 | 0.986 | -0.002 [-0.005, -0.000] | 0.271 | 0.949 | 0.944 | -0.006 [-0.013, -0.001] | 0.175 |
| ChatGPT | 0.983 | 0.984 | +0.001 [-0.004, +0.006] | 1.000 | 0.917 | 0.924 | +0.007 [-0.009, +0.074] | 0.946 |
| Gemini | 0.975 | 0.976 | +0.001 [-0.004, +0.007] | 1.000 | 0.926 | 0.919 | -0.007 [-0.107, +0.021] | 0.946 |

## 72 diagrams, strict

| Model | micro v1.0 | micro v1.0+M | diff [95% CI] | p (Holm) | macro v1.0 | macro v1.0+M | diff [95% CI] | p (Holm) |
|---|---|---|---|---|---|---|---|---|
| Claude | 0.958 | 0.956 | -0.002 [-0.006, +0.001] | 0.744 | 0.914 | 0.907 | -0.006 [-0.016, +0.001] | 0.565 |
| ChatGPT | 0.954 | 0.957 | +0.003 [-0.002, +0.010] | 0.744 | 0.869 | 0.882 | +0.013 [-0.007, +0.082] | 0.565 |
| Gemini | 0.949 | 0.953 | +0.004 [-0.003, +0.011] | 0.744 | 0.844 | 0.843 | -0.002 [-0.128, +0.019] | 0.810 |

## 72 diagrams, lenient

| Model | micro v1.0 | micro v1.0+M | diff [95% CI] | p (Holm) | macro v1.0 | macro v1.0+M | diff [95% CI] | p (Holm) |
|---|---|---|---|---|---|---|---|---|
| Claude | 0.987 | 0.985 | -0.003 [-0.006, -0.000] | 0.285 | 0.939 | 0.931 | -0.008 [-0.018, -0.000] | 0.195 |
| ChatGPT | 0.981 | 0.982 | +0.001 [-0.004, +0.006] | 1.000 | 0.899 | 0.907 | +0.008 [-0.010, +0.079] | 0.921 |
| Gemini | 0.975 | 0.976 | +0.001 [-0.005, +0.007] | 1.000 | 0.865 | 0.865 | -0.001 [-0.129, +0.017] | 0.922 |

## Replies

- v1.0 claude: 234/234 usable, 0 fenced, tokens in/out 661,164/296,928, model claude-opus-5-5
- v1.0 openai: 234/234 usable, 0 fenced, tokens in/out 509,508/215,231, model gpt-6-astra
- v1.0 gemini: 234/234 usable, 84 fenced, tokens in/out 613,614/982,472, model gemini-3.1-pro-preview
- v1.0+M claude: 234/234 usable, 0 fenced, tokens in/out 1,014,270/290,144, model claude-opus-5-5
- v1.0+M openai: 234/234 usable, 0 fenced, tokens in/out 754,506/215,052, model gpt-6-astra
- v1.0+M gemini: 234/234 usable, 111 fenced, tokens in/out 863,058/1,085,461, model gemini-3.1-pro-preview
