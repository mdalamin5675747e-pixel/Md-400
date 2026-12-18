def sub(f, old, new):
    s = open(f, encoding="utf-8").read()
    assert old in s, (f, old)
    open(f, "w", encoding="utf-8").write(s.replace(old, new, 1))
m="main.py"
sub(m, '"shop_extra",', '"shop_extra", "autopay",')
sub(m, "async def start_web_server():", "async def start_web_server(bot):")
sub(m, "    runner = web.AppRunner(app)", '''    from autopay import webhook
    app.router.add_post("/sms/{key}", webhook(bot))
    runner = web.AppRunner(app, access_log=None)''')
sub(m, "    runner = await start_web_server()\n    bot, dp = Bot(config.bot_token), Dispatcher()\n",
       "    bot, dp = Bot(config.bot_token), Dispatcher()\n    runner = await start_web_server(bot)\n")
sub("db.py", "CREATE TABLE IF NOT EXISTS shop_user_coupon", '''CREATE TABLE IF NOT EXISTS shop_sms(
    trxid TEXT PRIMARY KEY, method TEXT NOT NULL, amount REAL NOT NULL,
    created REAL NOT NULL, used_payment INTEGER
);
CREATE TABLE IF NOT EXISTS shop_user_coupon''')
c="commerce.py"
sub(c, "(parts[1].strip(), pay_id))\n    except sqlite3", "(parts[1].strip().upper(), pay_id))\n    except sqlite3")
sub(c, '''    await admin_log(bot, f"💳 পেমেন্ট যাচাই প্রয়োজন''', '''    import autopay  # এখানে import: autopay নিজে commerce ব্যবহার করে
    if await autopay.try_approve(bot, pay_id):
        return
    await admin_log(bot, f"💳 পেমেন্ট যাচাই প্রয়োজন''')
sub("docker-compose.yml", "    env_file: .env\n", '    env_file: .env\n    ports:\n      - "10000:10000"\n')
