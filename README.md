# Kindle Daily Reader

**每天从五篇里选一篇，把想读的长文带到 Kindle 上。**

这是一个面向中文读者的 AI 阅读技能，附带可独立运行的 EPUB 3 制作与校验脚本。你可以让助手找文章，也可以带上自己的原文。读英文时，正文保留英文，译文和生词释义放在可点击的脚注里。

## 试一试

> 今天只有 15 分钟。推荐五篇关于城市、科学史或经济的文章。我喜欢有具体人物和事件的叙述，英文控制在 8 分钟以内。

每篇候选列出原标题、作者与简介、两句内容概括、语言、读时和原文链接。节选会标明章回或起止范围。回复一个编号，助手会核对文本和使用许可，生成并检查 EPUB。

> 第 2 篇。只给我文件。

> 这次的英文难度正好。下次多找研究者讲自己早期判断失误的访谈。

反馈默认只用于当前对话。若助手支持私有存储，也可以明确授权它记住偏好。选择一篇仅表示感兴趣，不会自动标为已读或好评。

## 安装

1. 在 GitHub 仓库首页通过 **Code → Download ZIP** 下载源码。检查 [SKILL.md](SKILL.md) 和 [scripts](scripts)。
2. 在提供技能上传的 ChatGPT 环境中，打开 **插件 → 技能 → 添加 → 从电脑上传**。若需要以技能名称作为目录名，解压后把含 SKILL.md 的文件夹命名为 `kindle-daily-reader`，再按客户端要求导入。其他兼容客户端可将该文件夹放入其技能目录。
3. 发一句「使用 Kindle Daily Reader，推荐今天值得读的五篇文章」。如果已有同名私人版本，请先备份，避免覆盖私有设置。

检索原文需要联网，制书需要助手能执行 Python 并返回文件。选文、翻译和脚注内容由助手准备。脚本只负责离线排版和校验，无需 API 密钥，也不会自行运行定时任务。

## 阅读与投递

- **中文**　默认转简体，保留措辞、原注和标题。转简前保留原始版本。
- **英文**　句末链接指向中文译注，重点词语在首次出现处附语境释义。脚注显示方式取决于设备和阅读软件。
- **文件**　默认只在对话里交付。可自行通过 [Send to Kindle](https://www.amazon.com/sendtokindle) 导入。
- **邮件（可选）**　在私聊里提供自己的 Kindle 收件地址，并在 Kindle 个人文档设置中认可发件邮箱。助手需有可发送附件的邮件工具和你的明确授权。发送前查重，无法确认发送状态时不会自动重发。

不要把邮箱、登录凭据、阅读记录或个人文章写入公开仓库和 Issue。模板见 [阅读偏好](references/reading-preferences.md)。只处理公版、获许可或你有权使用的内容，遵守来源的复制、翻译及署名条件。无法确认权限或完整性时，助手会说明限制。

## 本地试做一本英文小样

在仓库根目录运行下列命令。需要 Python 3.10 或更高版本，仅使用标准库。示例是原创的两句话，链接为占位符。

```bash
python3 scripts/epub.py build --source examples/bridge.json --annotations examples/bridge-notes.json --output bridge.epub
python3 scripts/epub.py validate --source examples/bridge.json --annotations examples/bridge-notes.json --epub bridge.epub
python3 scripts/test_epub.py
```

预期结果为 2 条句译、2 条词注，原文一致且脚注能往返。中文输入省略 `--annotations`。详见 [输入格式和命令](references/epub-input.md)。

测试覆盖中文图表、英文双向脚注、缺失译注、重复词注和内容篡改。脚本核对的是 EPUB 与所提供输入的一致性。原文来源、翻译质量和授权仍需人工检查。

本项目独立开发，与 Amazon 或 Kindle 官方无隶属关系。
