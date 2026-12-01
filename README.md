# 👑 KING-PANEL
پنل سبک + هسته Xray + انجینکس در یک سرویس Railway | مشابه Jinx ولی با اسم KING

## نصب در ۷ قدم
1. همه فایل های این پوشه را در ریشه یک ریپوی گیت هاب بریز
2. `Dockerfile.txt` را به `Dockerfile` تغییر نام بده
3. `nginxconftemplate.txt` را به `nginx.conf.template` تغییر نام بده
4. در Railway بزن New Project -> Deploy from GitHub repo و ریپو را انتخاب کن
5. Region را بزار EU West Amsterdam
6. Volume اضافه کن با مسیر `/var/lib/king-panel`
7. Networking -> Generate Domain روی پورت `8080` بعد Redeploy

ورود اول:
- آدرس: `https://YOUR-DOMAIN.up.railway.app/dashboard`
- یوزر: `admin` پسورد: `admin`

## کانفیگ ها
| نام | پروتکل | انتقال |
|---|---|---|
| KING-Pro | VLESS | WS + ed=2560 |
| KING-Flash | VLESS | WS |
| KING-Fire | Trojan | WS |
| KING-Diamond | VMess | WS |
| KING-Night | VLESS | HTTPUpgrade |

## متغیرهای اختیاری Railway
- `PANEL_DOMAIN` دامنه شخصی
- `ADMIN_USER` پیش فرض admin
- `ADMIN_PASS` پیش فرض admin
- `DATA_DIR` پیش فرض /var/lib/king-panel

## وضعیت زنده
`https://YOUR-DOMAIN/king-status`
صفحه اشتراک کاربر:
`https://YOUR-DOMAIN/pass/<SUB_TOKEN>`
لینک ساب خام:
`https://YOUR-DOMAIN/sub/<SUB_TOKEN>`

نکته: روی Railway تلس روی لبه Railway انجام می شود، داخل کانتینر همه چیز http روی 8080 است. مسیرها با SECRET تصادفی `/cdn/<SECRET>/...` ساخته می شوند و در فایل `secret.txt` روی Volume ذخیره می مانند تا با ری دیپلوی عوض نشوند.