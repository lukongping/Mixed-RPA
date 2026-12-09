export type FieldType = 'text' | 'number' | 'select' | 'checkbox' | 'textarea' | 'color' | 'select-action' | 'file';

export interface FieldSchema {
  key: string;
  label: string;
  type: FieldType;
  hint?: string;
  placeholder?: string;
  options?: Array<{ label: string; value: string }>;
  defaultValue?: any;
  showWhen?: (config: Record<string, any>) => boolean;
  group?: string;
  fileOptions?: { title?: string; save?: boolean; filetypes?: Array<[string, string]> };
}

export interface NodeSchema {
  type: string;
  label: string;
  fields: FieldSchema[];
}

// 需要显示 selector / index / timeoutMs 的动作集合
const NEEDS_SELECTOR = ['click', 'double_click', 'middle_click', 'input', 'extract_text', 'wait', 'hover', 'drag', 'scroll_wheel'];
const NEEDS_INDEX = ['click', 'double_click', 'middle_click', 'input', 'extract_text', 'hover'];
const NEEDS_TIMEOUT = ['click', 'double_click', 'middle_click', 'input', 'extract_text', 'wait', 'hover', 'drag', 'js'];
const NEEDS_SESSION = ['navigate', 'click', 'double_click', 'middle_click', 'input', 'extract_text', 'wait', 'hover', 'drag', 'js', 'scroll', 'scroll_wheel', 'screenshot', 'wait_response', 'auto_close_popups', 'load_environment'];

// ============================================================
// 开始 start
// ============================================================
const startSchema: NodeSchema = {
  type: 'start',
  label: '开始',
  fields: [
    { key: 'note', label: '备注说明', type: 'text', placeholder: '例如：启动登录流程', hint: '仅用于标注此节点的作用，不影响执行' },
  ],
};

// ============================================================
// 浏览器操作 browser_action
// ============================================================
const browserActionSchema: NodeSchema = {
  type: 'browser_action',
  label: '浏览器操作',
  fields: [
    { key: 'action', label: '动作', type: 'select', hint: '一个节点只做一件事，需要多个动作请串联多个节点。例如：启动浏览器 → 打开网页 → 点击按钮', options: [
      { label: '🚀 启动浏览器', value: 'start' },
      { label: '🌐 打开网页', value: 'navigate' },
      { label: '👆 点击元素', value: 'click' },
      { label: '👆👆 双击元素', value: 'double_click' },
      { label: '🖱 中键点击元素', value: 'middle_click' },
      { label: '🖱 悬停元素', value: 'hover' },
      { label: '✋ 拖拽元素', value: 'drag' },
      { label: '⌨ 输入文字', value: 'input' },
      { label: '📝 提取文字', value: 'extract_text' },
      { label: '⏳ 等待元素', value: 'wait' },
      { label: '📜 滚动页面(JS)', value: 'scroll' },
      { label: '🖱 滚轮滚动(系统鼠标)', value: 'scroll_wheel' },
      { label: '📷 截图', value: 'screenshot' },
      { label: '⚡ 执行 JS', value: 'js' },
      { label: '🔌 等待网络响应', value: 'wait_response' },
      { label: '🚫 自动关闭弹窗', value: 'auto_close_popups' },
      { label: '💾 加载浏览器环境', value: 'load_environment' },
      { label: '❌ 关闭浏览器', value: 'close' },
    ], defaultValue: 'start' },

    // ============== start 专属 ==============
    { key: 'attachMode', label: '连接已有浏览器', type: 'checkbox', hint: '不启动新浏览器，而是连接到用户已打开的 Chrome/Edge（需用 --remote-debugging-port=9222 启动）。用户自己打开页面，RPA 直接在上面操作。', defaultValue: false, showWhen: c => c.action === 'start' },
    { key: 'cdpEndpoint', label: 'CDP 调试地址', type: 'text', placeholder: 'http://127.0.0.1:9222', hint: '勾选"连接已有浏览器"时使用。用户需用 chrome.exe --remote-debugging-port=9222 启动浏览器', defaultValue: 'http://127.0.0.1:9222', showWhen: c => c.action === 'start' && c.attachMode },
    { key: 'enableDebugging', label: '开启调试端口', type: 'checkbox', hint: '启动新浏览器时自动开启 --remote-debugging-port=9222，方便后续连接或调试', defaultValue: false, showWhen: c => c.action === 'start' && !c.attachMode },
    { key: 'debuggingPort', label: '调试端口', type: 'number', defaultValue: 9222, hint: '默认 9222，和其他程序冲突时可改', showWhen: c => c.action === 'start' && !c.attachMode && c.enableDebugging },
    { key: 'headless', label: '无头模式', type: 'checkbox', hint: '不显示浏览器窗口，后台静默运行（服务器/CI 环境用）', defaultValue: false, showWhen: c => c.action === 'start' && !c.attachMode },
    { key: 'channel', label: '浏览器类型', type: 'select', hint: '使用系统已安装的浏览器', options: [
      { label: 'Chrome', value: 'chrome' },
      { label: 'Edge', value: 'msedge' },
    ], defaultValue: 'chrome', showWhen: c => c.action === 'start' && !c.attachMode },
    { key: 'executablePath', label: '浏览器路径', type: 'text', placeholder: '留空自动探测', hint: '例如：G:\\App\\Chrome\\Application\\chrome.exe。系统 Chrome 不在默认路径时填写', showWhen: c => c.action === 'start' && !c.attachMode },
    { key: 'args', label: '启动参数', type: 'textarea', placeholder: '["--no-sandbox", "--disable-gpu"]', hint: '数组格式的 Chrome 启动参数，一般留空', showWhen: c => c.action === 'start' && !c.attachMode },
    { key: 'userDataDir', label: '用户数据目录', type: 'text', placeholder: '留空使用临时目录', hint: '指定 Chrome 用户数据目录，可保留登录状态和插件', showWhen: c => c.action === 'start' && !c.attachMode },
    { key: 'locale', label: '语言环境', type: 'select', options: [
      { label: '简体中文', value: 'zh-CN' },
      { label: 'English', value: 'en-US' },
    ], defaultValue: 'zh-CN', showWhen: c => c.action === 'start' && !c.attachMode },
    { key: 'maximize', label: '窗口最大化', type: 'checkbox', hint: '启动浏览器时自动最大化窗口（推荐），不勾则使用下方指定的宽高', defaultValue: true, showWhen: c => c.action === 'start' && !c.attachMode },
    { key: 'width', label: '窗口宽度', type: 'number', defaultValue: 1280, hint: '仅在"窗口最大化"未勾选时生效', showWhen: c => c.action === 'start' && !c.attachMode && !c.maximize },
    { key: 'height', label: '窗口高度', type: 'number', defaultValue: 800, hint: '仅在"窗口最大化"未勾选时生效', showWhen: c => c.action === 'start' && !c.attachMode && !c.maximize },
    { key: 'noDefaultViewport', label: '页面跟随窗口大小', type: 'checkbox', hint: '勾选后页面内容自动填满整个浏览器窗口（推荐），不勾则使用下方指定的视口大小', defaultValue: true, showWhen: c => c.action === 'start' && !c.attachMode },
    { key: 'viewportWidth', label: '视口宽度', type: 'number', defaultValue: 1280, hint: '仅在"页面跟随窗口大小"未勾选时生效，默认 1280', showWhen: c => c.action === 'start' && !c.noDefaultViewport },
    { key: 'viewportHeight', label: '视口高度', type: 'number', defaultValue: 720, hint: '仅在"页面跟随窗口大小"未勾选时生效，默认 720', showWhen: c => c.action === 'start' && !c.noDefaultViewport },
    { key: 'ignoreHTTPSErrors', label: '忽略 HTTPS 错误', type: 'checkbox', hint: '允许访问自签名证书的网站（不安全）', defaultValue: false, showWhen: c => c.action === 'start' },
    { key: 'userAgent', label: '自定义 User-Agent', type: 'text', placeholder: '留空使用默认', hint: '自定义浏览器 User-Agent 字符串，一般留空', showWhen: c => c.action === 'start' },
    { key: 'storageStatePath', label: '登录状态文件路径', type: 'text', placeholder: '例如：./auth-state.json', hint: '从保存的状态文件恢复登录态和 Cookie', showWhen: c => c.action === 'start' },
    { key: 'proxy', label: '代理配置 (JSON)', type: 'textarea', placeholder: '{"server": "http://127.0.0.1:7890", "username": "", "password": ""}', hint: 'HTTP/SOCKS 代理配置，一般留空', showWhen: c => c.action === 'start' },
    { key: 'extraHTTPHeaders', label: '默认请求头 (JSON)', type: 'textarea', placeholder: '{"X-Custom-Header": "value"}', hint: '所有请求自动附带的 HTTP 头，一般留空', showWhen: c => c.action === 'start' },

    // ============== navigate 专属 ==============
    { key: 'url', label: '网址 URL', type: 'text', placeholder: 'https://www.example.com', hint: '要打开的完整网址（含 http:// 或 https://）', showWhen: c => c.action === 'navigate' },
    { key: 'waitUntil', label: '等待时机', type: 'select', hint: '什么时候算页面加载完成', options: [
      { label: 'HTML 解析完（推荐，最快）', value: 'domcontentloaded' },
      { label: '所有资源加载完', value: 'load' },
      { label: '网络空闲 500ms（最稳）', value: 'networkidle' },
    ], defaultValue: 'domcontentloaded', showWhen: c => c.action === 'navigate' },
    { key: 'timeoutMs', label: '超时(毫秒)', type: 'number', defaultValue: 30000, hint: '30000 = 30 秒，加载太慢会报错', showWhen: c => c.action === 'navigate' },

    // ============== selector 通用（click/double_click/input/extract/wait/hover/drag）==============
    { key: 'selector', label: 'CSS 选择器', type: 'text', placeholder: '#submit-btn 或 .class-name', hint: 'Chrome 右键元素 → 检查 → 右键高亮行 → Copy → Copy selector。也可以用 XPath：xpath=//button[text()="确定"]', showWhen: c => NEEDS_SELECTOR.includes(c.action) },
    { key: 'index', label: '第几个匹配', type: 'number', defaultValue: 0, hint: '0 = 第 1 个，1 = 第 2 个，以此类推。页面有多个相同按钮时使用', showWhen: c => NEEDS_INDEX.includes(c.action) },
    { key: 'timeoutMs', label: '等待超时(毫秒)', type: 'number', defaultValue: 10000, hint: '10000 = 10 秒，等待元素出现的最长时间', showWhen: c => NEEDS_TIMEOUT.includes(c.action) },

    // ============== 交互方式（系统鼠标 vs DOM） ==============
    { key: 'interactionMode', label: '交互方式', type: 'select', hint: 'DOM 方式速度快但可能被反检测；系统鼠标用真实 Windows API 模拟操作，更像真人但需要浏览器窗口可见。中键点击和滚轮滚动只能用系统鼠标。', options: [
      { label: 'DOM 控制（Playwright，快速稳定）', value: 'dom' },
      { label: '系统鼠标（Windows API，真实模拟）', value: 'system' },
    ], defaultValue: 'dom', showWhen: c => ['click', 'double_click', 'middle_click', 'input', 'hover', 'drag', 'scroll_wheel'].includes(c.action) },

    // ============== 系统鼠标专属参数 ==============
    { key: 'clickOffsetX', label: '点击偏移 X(像素)', type: 'number', defaultValue: 0, hint: '相对元素中心的水平偏移，正数向右', showWhen: c => c.interactionMode === 'system' && ['click', 'double_click', 'middle_click', 'input', 'hover', 'scroll_wheel'].includes(c.action) },
    { key: 'clickOffsetY', label: '点击偏移 Y(像素)', type: 'number', defaultValue: 0, hint: '相对元素中心的垂直偏移，正数向下', showWhen: c => c.interactionMode === 'system' && ['click', 'double_click', 'middle_click', 'input', 'hover', 'scroll_wheel'].includes(c.action) },
    { key: 'mouseCurve', label: '鼠标曲线移动', type: 'checkbox', hint: '勾选则模拟真人曲线移动鼠标，不勾则直线瞬移', defaultValue: true, showWhen: c => c.interactionMode === 'system' && ['click', 'double_click', 'middle_click', 'input', 'hover', 'drag', 'scroll_wheel'].includes(c.action) },
    { key: 'randomDelay', label: '点击前随机延时', type: 'checkbox', hint: '移动到目标后随机等待 30-180ms 再点击，更像真人', defaultValue: true, showWhen: c => c.interactionMode === 'system' && ['click', 'double_click', 'middle_click', 'input'].includes(c.action) },
    { key: 'pressDurationMinMs', label: '按下最短时间(毫秒)', type: 'number', defaultValue: 35, hint: '鼠标按下的最短持续时间', showWhen: c => c.interactionMode === 'system' && ['click', 'double_click', 'middle_click'].includes(c.action) },
    { key: 'pressDurationMaxMs', label: '按下最长时间(毫秒)', type: 'number', defaultValue: 130, hint: '鼠标按下的最长持续时间', showWhen: c => c.interactionMode === 'system' && ['click', 'double_click', 'middle_click'].includes(c.action) },
    { key: 'typeIntervalMinMs', label: '打字最短间隔(毫秒)', type: 'number', defaultValue: 20, hint: '每两个字符之间的最短等待时间', showWhen: c => c.interactionMode === 'system' && c.action === 'input' },
    { key: 'typeIntervalMaxMs', label: '打字最长间隔(毫秒)', type: 'number', defaultValue: 80, hint: '每两个字符之间的最长等待时间', showWhen: c => c.interactionMode === 'system' && c.action === 'input' },
    { key: 'hoverDurationMs', label: '悬停时长(毫秒)', type: 'number', defaultValue: 500, showWhen: c => (c.interactionMode === 'system' && c.action === 'hover') || (c.action === 'hover' && c.interactionMode !== 'system') },
    { key: 'deltaX', label: '拖拽偏移 X(像素)', type: 'number', defaultValue: 100, hint: '正数向右，负数向左', showWhen: c => c.interactionMode === 'system' && c.action === 'drag' },
    { key: 'deltaY', label: '拖拽偏移 Y(像素)', type: 'number', defaultValue: 0, hint: '正数向下，负数向上', showWhen: c => c.interactionMode === 'system' && c.action === 'drag' },
    { key: 'dragDurationMs', label: '拖拽总时长(毫秒)', type: 'number', defaultValue: 800, showWhen: c => c.interactionMode === 'system' && c.action === 'drag' },
    { key: 'wheelDeltaX', label: '滚轮横向滚动(格数)', type: 'number', defaultValue: 0, hint: '正数向右，负数向左。一般电脑为 0。1格=120像素(WHEEL_DELTA)', showWhen: c => c.action === 'scroll_wheel' },
    { key: 'wheelDeltaY', label: '滚轮纵向滚动(格数)', type: 'number', defaultValue: -3, hint: '正数向下滚动，负数向上滚动。1格=120像素(WHEEL_DELTA)。默认-3=360像素≈1/3屏，抖音/视频需切到下一视频可调到-8~-15', showWhen: c => c.action === 'scroll_wheel' },
    { key: 'scrollAtX', label: '滚动位置X(屏幕坐标)', type: 'number', hint: '（可选）滚轮前将鼠标移动到此屏幕坐标。不填=自动用前一个OCR定位结果坐标/窗口中心', showWhen: c => c.action === 'scroll_wheel' && c.interactionMode === 'system' },
    { key: 'scrollAtY', label: '滚动位置Y(屏幕坐标)', type: 'number', hint: '（可选）与scrollAtX配合使用。不填=自动用前一个OCR定位结果坐标/窗口中心', showWhen: c => c.action === 'scroll_wheel' && c.interactionMode === 'system' },
    { key: 'mouseCursorPosition', label: '自动定位鼠标到', type: 'select', hint: '未指定scrollAtX/Y时，鼠标滚轮前自动移动的位置（窗口中心 = 大部分抖音/视频场景最佳）', defaultValue: 'window_center', options: [
      { label: '窗口中心（推荐，抖音/视频）', value: 'window_center' },
      { label: '前一个视觉识别结果（OCR/ORB/DOM的点击坐标）', value: 'previous_result' },
      { label: '不动（当前鼠标位置）', value: 'none' },
    ], showWhen: c => c.action === 'scroll_wheel' && c.interactionMode === 'system' },

    // ============== click 专属 ==============
    { key: 'force', label: '强制点击', type: 'checkbox', hint: '即使元素被遮挡或不可见也强制点击（一般不勾）', defaultValue: false, showWhen: c => c.action === 'click' },

    // ============== input 专属 ==============
    { key: 'text', label: '输入内容', type: 'textarea', placeholder: '要输入的文字，支持 {{变量}}', showWhen: c => c.action === 'input' },
    { key: 'clear', label: '先清空再输入', type: 'checkbox', hint: '勾选则先清空输入框再输入新内容', defaultValue: true, showWhen: c => c.action === 'input' },
    { key: 'typeHumanLike', label: '模拟人工逐字输入', type: 'checkbox', hint: '逐字符输入而不是一次性粘贴，更像真人操作（防检测）', defaultValue: false, showWhen: c => c.action === 'input' },
    { key: 'delayMs', label: '逐字间隔(毫秒)', type: 'number', defaultValue: 40, hint: '仅在"模拟人工"模式下生效，值越大打字越慢', showWhen: c => c.action === 'input' && c.typeHumanLike },

    // ============== wait 专属 ==============
    { key: 'state', label: '等待状态', type: 'select', options: [
      { label: '等元素出现(可见)', value: 'visible' },
      { label: '等元素消失(隐藏)', value: 'hidden' },
      { label: '等元素附加到 DOM', value: 'attached' },
      { label: '等元素从 DOM 移除', value: 'detached' },
    ], defaultValue: 'visible', showWhen: c => c.action === 'wait' },

    // ============== drag 专属 ==============
    { key: 'targetSelector', label: '目标元素 CSS 选择器', type: 'text', placeholder: '#target-element', hint: '拖拽到的目标位置元素', showWhen: c => c.action === 'drag' },
    { key: 'targetIndex', label: '目标第几个匹配', type: 'number', defaultValue: 0, showWhen: c => c.action === 'drag' },

    // ============== scroll 专属 ==============
    { key: 'deltaX', label: '水平滚动(像素)', type: 'number', defaultValue: 0, hint: '正数 = 向右滚动，负数 = 向左滚动', showWhen: c => c.action === 'scroll' },
    { key: 'deltaY', label: '垂直滚动(像素)', type: 'number', defaultValue: -600, hint: '正数 = 向下滚动，负数 = 向上滚动（抖音下一个视频用 -600）', showWhen: c => c.action === 'scroll' },

    // ============== screenshot 专属 ==============
    { key: 'fullPage', label: '整页截图', type: 'checkbox', hint: '勾选则截取整个页面（含滚动部分），不勾只截可见区域', defaultValue: true, showWhen: c => c.action === 'screenshot' },
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'browserResult', hint: '截图的 Base64 数据存入此变量', showWhen: c => c.action === 'screenshot' },

    // ============== js 专属 ==============
    { key: 'code', label: 'JavaScript 代码', type: 'textarea', placeholder: "() => { return document.title; }", hint: '必须是一个函数：() => { ... }。可通过参数访问页面 DOM', showWhen: c => c.action === 'js' },
    { key: 'argument', label: '传入参数', type: 'textarea', placeholder: '任意值，会传给函数', hint: '作为参数传给上面的 JS 函数，支持 {{变量}}', showWhen: c => c.action === 'js' },
    { key: 'sandbox', label: '沙箱模式', type: 'checkbox', hint: '限制网络/存储等危险 API（默认勾选更安全）', defaultValue: true, showWhen: c => c.action === 'js' },
    { key: 'scriptTimeoutMs', label: '脚本超时(毫秒)', type: 'number', defaultValue: 5000, showWhen: c => c.action === 'js' },

    // ============== wait_response 专属 ==============
    { key: 'urlPattern', label: 'URL 匹配模式', type: 'text', placeholder: '**/api/**', hint: 'Glob 模式匹配的请求 URL，等待该请求响应完成', showWhen: c => c.action === 'wait_response' },
    { key: 'method', label: '请求方法', type: 'select', options: [
      { label: '不限', value: '' },
      { label: 'GET', value: 'GET' },
      { label: 'POST', value: 'POST' },
      { label: 'PUT', value: 'PUT' },
      { label: 'DELETE', value: 'DELETE' },
    ], defaultValue: '', showWhen: c => c.action === 'wait_response' },
    { key: 'timeoutMs', label: '等待超时(毫秒)', type: 'number', defaultValue: 15000, hint: '15000 = 15 秒，等待响应的最长时间', showWhen: c => c.action === 'wait_response' },

    // ============== auto_close_popups 专属 ==============
    { key: 'enabled', label: '启用自动关闭弹窗', type: 'checkbox', defaultValue: true, showWhen: c => c.action === 'auto_close_popups' },

    // ============== load_environment 专属 ==============
    { key: 'name', label: '环境名称', type: 'text', placeholder: '我的登录环境', hint: '之前保存的浏览器环境名称', showWhen: c => c.action === 'load_environment' },

    // ============== 通用：outputVariable（除 start/close 外）==============
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'browserResult', hint: '节点执行结果存入此变量（如提取的文字、截图数据等）', showWhen: c => !['start', 'close', 'screenshot', 'navigate', 'scroll'].includes(c.action) },

    // ============== 通用：sessionId ==============
    { key: 'sessionId', label: '会话 ID', type: 'text', defaultValue: 'default', hint: '多开浏览器时用不同 ID 区分（default / chrome2 / chrome3），一般不用改', showWhen: c => NEEDS_SESSION.includes(c.action) || c.action === 'close' },

    // ============== 通用：前置延时 ==============
    { key: 'preActionDelay', label: '前置延时配置', type: 'textarea', placeholder: '{"enabled": true, "minMs": 200, "maxMs": 500}', hint: '执行动作前的随机延时，模拟人类行为（防检测）。也可填行为档案名：quick 或 stealth', showWhen: c => !['start', 'close'].includes(c.action) },
  ],
};

// ============================================================
// 延时 delay
// ============================================================
const delaySchema: NodeSchema = {
  type: 'delay',
  label: '延时',
  fields: [
    { key: 'mode', label: '延时模式', type: 'select', options: [
      { label: '固定时长', value: 'fixed' },
      { label: '随机区间（模拟人类）', value: 'random' },
    ], defaultValue: 'fixed' },
    { key: 'milliseconds', label: '延时(毫秒)', type: 'number', defaultValue: 1000, hint: '1000 = 1 秒。3000 = 3 秒', showWhen: c => c.mode === 'fixed' },
    { key: 'minMilliseconds', label: '最小时长(毫秒)', type: 'number', defaultValue: 500, hint: '随机延时的下限', showWhen: c => c.mode === 'random' },
    { key: 'maxMilliseconds', label: '最大时长(毫秒)', type: 'number', defaultValue: 1500, hint: '随机延时的上限', showWhen: c => c.mode === 'random' },
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'actualDelayMs', hint: '实际延时毫秒数存入此变量' },
  ],
};

// ============================================================
// 变量赋值 set_variable
// ============================================================
const setVariableSchema: NodeSchema = {
  type: 'set_variable',
  label: '变量赋值',
  fields: [
    { key: 'name', label: '变量名', type: 'text', placeholder: 'myVariable', hint: '后续用 {{变量名}} 引用，例如 {{username}}' },
    { key: 'value', label: '变量值', type: 'textarea', placeholder: '任意值，支持 {{变量插值}}', hint: '文本直接写，数组用 [1,2,3]，对象用 {"a":1}' },
    { key: 'valueType', label: '值类型', type: 'select', hint: '声明值的类型，避免类型错误。不写会自动推断', options: [
      { label: '自动推断', value: '' },
      { label: '字符串', value: 'string' },
      { label: '数字', value: 'number' },
      { label: '整数', value: 'integer' },
      { label: '布尔', value: 'boolean' },
      { label: '数组', value: 'array' },
      { label: '对象/字典', value: 'dictionary' },
      { label: '空值', value: 'null' },
    ], defaultValue: 'string' },
  ],
};

// ============================================================
// 条件分支 condition
// ============================================================
const conditionSchema: NodeSchema = {
  type: 'condition',
  label: '条件分支',
  fields: [
    { key: 'expression', label: '条件表达式', type: 'textarea', placeholder: "status == 'ok' && count > 10", hint: '支持变量、比较（== != > < >= <=）、逻辑（&& || !）、内置函数。例：len(items) > 0、regexMatch(title, "^.*重要.*$")' },
    { key: 'strict', label: '严格模式', type: 'checkbox', hint: '勾选后表达式错误会中断流程，不勾则使用默认值', defaultValue: false },
    { key: 'defaultValue', label: '出错时默认值', type: 'select', options: [
      { label: '假（走假分支）', value: 'false' },
      { label: '真（走真分支）', value: 'true' },
    ], defaultValue: 'false' },
    { key: 'outputVariable', label: '结果变量名', type: 'text', defaultValue: 'condition', hint: '条件判断结果（true/false）存入此变量' },
  ],
};

// ============================================================
// 循环 loop
// ============================================================
const loopSchema: NodeSchema = {
  type: 'loop',
  label: '循环',
  fields: [
    { key: 'mode', label: '循环模式', type: 'select', options: [
      { label: '指定次数（For）', value: 'count' },
      { label: '🎲 区间随机次数', value: 'random_count' },
      { label: '无限循环', value: 'infinite' },
      { label: '条件循环（While）', value: 'while' },
    ], defaultValue: 'count' },
    { key: 'count', label: '循环次数', type: 'number', defaultValue: 3, hint: '3 表示子节点会被执行 3 次', showWhen: c => c.mode === 'count' },
    { key: 'minCount', label: '最小次数', type: 'number', defaultValue: 2, hint: '随机区间的下限（含）', showWhen: c => c.mode === 'random_count' },
    { key: 'maxCount', label: '最大次数', type: 'number', defaultValue: 8, hint: '随机区间的上限（含），运行时在此区间随机生成一个次数', showWhen: c => c.mode === 'random_count' },
    { key: 'expression', label: '循环条件', type: 'textarea', placeholder: "total < 100 && !stopped", hint: '条件为真时继续循环，为假时退出', showWhen: c => c.mode === 'while' },
    { key: 'indexVariable', label: '计数变量名', type: 'text', defaultValue: 'loopIndex', hint: '当前循环次数（从 0 开始）存入此变量。用 {{loopIndex}} 引用' },
  ],
};

// ============================================================
// 列表循环 foreach
// ============================================================
const foreachSchema: NodeSchema = {
  type: 'foreach',
  label: '列表循环',
  fields: [
    { key: 'items', label: '列表变量名', type: 'text', defaultValue: 'csvRows', hint: '数组类型的变量名，例如 CSV 加载输出的 csvRows、手动创建的 urls 数组' },
    { key: 'itemVariable', label: '当前元素变量名', type: 'text', defaultValue: 'row', hint: '每次循环的当前元素存入此变量。用 {{row}} 或 {{row.fieldName}} 引用' },
    { key: 'indexVariable', label: '索引变量名', type: 'text', defaultValue: 'rowIndex', hint: '当前索引（从 0 开始）存入此变量' },
  ],
};

// ============================================================
// 并行分支 parallel
// ============================================================
const parallelSchema: NodeSchema = {
  type: 'parallel',
  label: '并行分支',
  fields: [
    { key: 'mode', label: '完成模式', type: 'select', options: [
      { label: '等所有分支完成（All）', value: 'all' },
      { label: '任一完成即结束（Any）', value: 'any' },
    ], defaultValue: 'all' },
    { key: 'mergeStrategy', label: '变量合并策略', type: 'select', options: [
      { label: '后完成覆盖先完成', value: 'last_wins' },
      { label: '用分支命名空间隔离', value: 'namespace' },
    ], defaultValue: 'last_wins' },
    { key: 'joinNodeId', label: '汇合节点 ID', type: 'text', placeholder: '留空自动推断', hint: '所有分支完成后要执行的下一个节点 ID，一般留空' },
  ],
};

// ============================================================
// 子工作流 subworkflow
// ============================================================
const subworkflowSchema: NodeSchema = {
  type: 'subworkflow',
  label: '子工作流',
  fields: [
    { key: 'path', label: '子工作流文件路径', type: 'text', placeholder: './examples/control-flow.workflow.json' },
    { key: 'startNodeId', label: '起始节点 ID', type: 'text', placeholder: '留空从 start 开始', hint: '指定子工作流从哪个节点开始执行，一般留空' },
    { key: 'variables', label: '传入变量 (JSON)', type: 'textarea', placeholder: '{"input": "hello", "userId": 123}', hint: '子工作流启动时的初始变量，支持 {{变量插值}}' },
    { key: 'outputPrefix', label: '输出变量前缀', type: 'text', placeholder: '如 child_', hint: '子工作流的所有输出变量会加上此前缀，避免命名冲突。例：变量 result 会变成 child_result' },
  ],
};

// ============================================================
// CSV 加载 csv_load
// ============================================================
const csvLoadSchema: NodeSchema = {
  type: 'csv_load',
  label: 'CSV 加载',
  fields: [
    { key: 'path', label: 'CSV 文件路径', type: 'text', placeholder: './data/users.csv', hint: '相对路径从项目根目录开始' },
    { key: 'encoding', label: '文件编码', type: 'select', options: [
      { label: 'UTF-8（带 BOM，Excel 导出）', value: 'utf-8-sig' },
      { label: 'UTF-8', value: 'utf-8' },
      { label: 'GBK（中文 Excel 另存）', value: 'gbk' },
    ], defaultValue: 'utf-8-sig' },
    { key: 'delimiter', label: '分隔符', type: 'select', options: [
      { label: '逗号（,）标准 CSV', value: ',' },
      { label: '制表符（Tab）', value: '\t' },
      { label: '分号（;）', value: ';' },
      { label: '竖线（|）', value: '|' },
    ], defaultValue: ',' },
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'csvRows', hint: 'CSV 数据存入此变量（数组，每行一个对象，首行作为字段名）' },
  ],
};

// ============================================================
// 日志 log
// ============================================================
const logSchema: NodeSchema = {
  type: 'log',
  label: '日志',
  fields: [
    { key: 'message', label: '日志内容', type: 'textarea', placeholder: "处理了 {{loopIndex}} 条数据，标题：{{browserResult.text}}", hint: '支持 {{变量插值}}，会显示在底部运行日志区' },
    { key: 'level', label: '日志级别', type: 'select', options: [
      { label: '调试（灰色小字）', value: 'debug' },
      { label: '信息（白色默认）', value: 'info' },
      { label: '警告（黄色）', value: 'warning' },
      { label: '错误（红色）', value: 'error' },
    ], defaultValue: 'info' },
  ],
};

// ============================================================
// 剪贴板 clipboard
// ============================================================
const clipboardSchema: NodeSchema = {
  type: 'clipboard',
  label: '剪贴板',
  fields: [
    { key: 'action', label: '动作', type: 'select', options: [
      { label: '📖 读取剪贴板', value: 'read' },
      { label: '✏ 写入剪贴板', value: 'write' },
    ], defaultValue: 'read' },
    { key: 'value', label: '写入内容', type: 'textarea', placeholder: '要写入剪贴板的内容，支持 {{变量}}', hint: '仅在写入模式下使用', showWhen: c => c.action === 'write' },
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'clipboard', hint: '读取模式下，剪贴板内容存入此变量', showWhen: c => c.action === 'read' },
  ],
};

// ============================================================
// 文件读取 file_read
// ============================================================
const fileReadSchema: NodeSchema = {
  type: 'file_read',
  label: '文件读取',
  fields: [
    { key: 'path', label: '文件路径', type: 'file', placeholder: './input.txt 或 C:/data/config.json', fileOptions: { title: '选择要读取的文件' } },
    { key: 'format', label: '读取方式', type: 'select', options: [
      { label: '纯文本（字符串）', value: 'text' },
      { label: 'JSON（自动解析为对象）', value: 'json' },
    ], defaultValue: 'text' },
    { key: 'encoding', label: '文件编码', type: 'select', options: [
      { label: 'UTF-8', value: 'utf-8' },
      { label: 'GBK', value: 'gbk' },
    ], defaultValue: 'utf-8' },
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'fileContent' },
  ],
};

// ============================================================
// 文件写入 file_write
// ============================================================
const fileWriteSchema: NodeSchema = {
  type: 'file_write',
  label: '文件写入',
  fields: [
    { key: 'path', label: '文件路径', type: 'file', placeholder: './output/result.txt', fileOptions: { title: '选择要写入的文件', save: true } },
    { key: 'content', label: '写入内容', type: 'textarea', placeholder: '支持 {{变量插值}}', hint: 'JSON 模式下可以是对象/数组，会自动序列化' },
    { key: 'append', label: '追加模式', type: 'checkbox', hint: '勾选则在文件末尾追加内容，不勾选则覆盖整个原文件', defaultValue: false },
    { key: 'format', label: '写入格式', type: 'select', options: [
      { label: '纯文本', value: 'text' },
      { label: 'JSON（自动序列化）', value: 'json' },
    ], defaultValue: 'text' },
    { key: 'encoding', label: '文件编码', type: 'select', options: [
      { label: 'UTF-8', value: 'utf-8' },
      { label: 'GBK', value: 'gbk' },
    ], defaultValue: 'utf-8' },
  ],
};

// ============================================================
// HTTP 请求 http_request
// ============================================================
const httpRequestSchema: NodeSchema = {
  type: 'http_request',
  label: 'HTTP 请求',
  fields: [
    { key: 'method', label: '请求方法', type: 'select', options: [
      { label: 'GET', value: 'GET' },
      { label: 'POST', value: 'POST' },
      { label: 'PUT', value: 'PUT' },
      { label: 'DELETE', value: 'DELETE' },
      { label: 'PATCH', value: 'PATCH' },
      { label: 'HEAD', value: 'HEAD' },
      { label: 'OPTIONS', value: 'OPTIONS' },
    ], defaultValue: 'GET' },
    { key: 'url', label: '请求 URL', type: 'text', placeholder: 'https://api.example.com/data', hint: '支持 {{变量插值}}' },
    { key: 'params', label: 'URL 查询参数 (JSON)', type: 'textarea', placeholder: '{"page": 1, "size": 10, "keyword": "{{query}}"}', hint: '会自动拼接到 URL 后面，支持 {{变量}}' },
    { key: 'headers', label: '请求头 (JSON)', type: 'textarea', placeholder: '{"Authorization": "Bearer {{token}}", "Content-Type": "application/json"}', hint: '支持 {{变量}}' },
    { key: 'body', label: '原始请求体', type: 'textarea', placeholder: '原始文本/表单数据', hint: '与 json 字段二选一，一般用 json 更方便' },
    { key: 'json', label: 'JSON 请求体', type: 'textarea', placeholder: '{"username": "{{user}}", "password": "{{pass}}"}', hint: '自动设置 Content-Type: application/json，支持 {{变量插值}}' },
    { key: 'timeoutSeconds', label: '超时(秒)', type: 'number', defaultValue: 30 },
    { key: 'raiseForStatus', label: '非 2xx 时报错', type: 'checkbox', hint: '勾选后 404/500 等响应码会中断流程并报错', defaultValue: true },
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'httpResponse', hint: '包含 status（状态码）、headers、text（文本）、json（解析后对象）四个字段' },
  ],
};

// ============================================================
// JS 脚本 js_script
// ============================================================
const jsScriptSchema: NodeSchema = {
  type: 'js_script',
  label: 'JS 脚本',
  fields: [
    { key: 'code', label: 'JavaScript 代码', type: 'textarea', placeholder: "// 可用 variables 读写工作流变量\nconst a = variables.get('a', 0);\nconst b = variables.get('b', 0);\nvariables.set('sum', a + b);\nresult = a + b;", hint: '支持 variables 字典读写工作流变量，赋值给 result 作为节点输出' },
    { key: 'sandbox', label: '沙箱模式', type: 'checkbox', hint: '限制文件/网络/系统调用等危险 API（默认勾选更安全）', defaultValue: true },
    { key: 'scriptTimeoutMs', label: '脚本超时(毫秒)', type: 'number', defaultValue: 5000 },
    { key: 'mergeVariables', label: '合并变量回工作流', type: 'checkbox', hint: '脚本中修改的 variables 会合并回工作流全局变量', defaultValue: true },
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'scriptResult', hint: 'result 的值会存入此变量' },
  ],
};

// ============================================================
// Python 脚本 python_script
// ============================================================
const pythonScriptSchema: NodeSchema = {
  type: 'python_script',
  label: 'Python 脚本',
  fields: [
    { key: 'code', label: 'Python 代码', type: 'textarea', placeholder: "# 可用 variables 字典读写工作流变量\na = variables.get('a', 0)\nb = variables.get('b', 0)\nresult = a + b\nvariables['sum'] = result", hint: '用 variables 字典读写工作流变量，赋值给 result 作为节点输出' },
    { key: 'sandbox', label: '沙箱模式', type: 'checkbox', hint: '限制文件/网络/系统调用、危险模块导入（默认勾选更安全）', defaultValue: true },
    { key: 'allowUnsafe', label: '允许危险操作', type: 'checkbox', hint: '沙箱关闭时需同时勾选此项才能执行危险操作（如文件 I/O、网络请求）', defaultValue: false, showWhen: c => !c.sandbox },
    { key: 'scriptTimeoutMs', label: '脚本超时(毫秒)', type: 'number', defaultValue: 5000 },
    { key: 'mergeVariables', label: '合并变量回工作流', type: 'checkbox', hint: '脚本中修改的 variables 会合并回工作流全局变量', defaultValue: true },
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'scriptResult', hint: 'result 的值会存入此变量' },
  ],
};

// ============================================================
// 高级等待 advanced_wait
// ============================================================
const advancedWaitSchema: NodeSchema = {
  type: 'advanced_wait',
  label: '高级等待',
  fields: [
    { key: 'kind', label: '等待类型', type: 'select', options: [
      { label: '等 DOM 元素（出现/消失）', value: 'dom' },
      { label: '等 URL 变化（跳转）', value: 'url' },
      { label: '等网络空闲（加载完）', value: 'network_idle' },
      { label: '等 API/网络响应', value: 'response' },
      { label: '等屏幕出现文字（OCR）', value: 'text' },
      { label: '等屏幕出现图像（ORB）', value: 'icon' },
    ], defaultValue: 'dom' },
    // dom
    { key: 'selector', label: 'CSS 选择器', type: 'text', placeholder: '.loading-spinner', showWhen: c => c.kind === 'dom' },
    { key: 'state', label: '等待状态', type: 'select', options: [
      { label: '等元素出现', value: 'visible' },
      { label: '等元素消失', value: 'hidden' },
    ], defaultValue: 'visible', showWhen: c => c.kind === 'dom' },
    // url
    { key: 'pattern', label: 'URL 正则', type: 'text', placeholder: '/success$ 或 https://example.com/dashboard', hint: 'URL 匹配此正则时算完成', showWhen: c => c.kind === 'url' },
    { key: 'waitUntil', label: '等待时机', type: 'select', options: [
      { label: 'HTML 解析完', value: 'domcontentloaded' },
      { label: '所有资源加载完', value: 'load' },
      { label: '网络空闲', value: 'networkidle' },
    ], defaultValue: 'domcontentloaded', showWhen: c => c.kind === 'url' },
    // response
    { key: 'urlPattern', label: 'URL 匹配模式', type: 'text', placeholder: '**/api/users/**', hint: '等待匹配此模式的请求响应完成', showWhen: c => c.kind === 'response' },
    // text/icon（OCR/ORB 视觉等待）
    { key: 'payload', label: '视觉参数 (JSON)', type: 'textarea', placeholder: '{"targetText": "登录成功", "matchMode": "contains", "language": "ch"}', hint: 'text 模式用 OCR 参数，icon 模式用 ORB 参数（含 assetId 或 templateBase64）', showWhen: c => c.kind === 'text' || c.kind === 'icon' },
    { key: 'pollIntervalMs', label: '轮询间隔(毫秒)', type: 'number', defaultValue: 300, hint: '视觉等待时每次检测的间隔', showWhen: c => c.kind === 'text' || c.kind === 'icon' },
    // 通用
    { key: 'timeoutMs', label: '超时(毫秒)', type: 'number', defaultValue: 10000, hint: '10000 = 10 秒，超过此时间还没等到就报错' },
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'waitResult' },
  ],
};

// ============================================================
// 告警通知 alert
// ============================================================
const alertSchema: NodeSchema = {
  type: 'alert',
  label: '告警通知',
  fields: [
    { key: 'method', label: '通知方式', type: 'select', options: [
      { label: '📄 写入日志文件', value: 'log' },
      { label: '💬 Windows 弹窗', value: 'popup' },
      { label: '🌐 HTTP Webhook', value: 'http' },
    ], defaultValue: 'log' },
    { key: 'message', label: '通知内容', type: 'textarea', placeholder: '支持 {{变量插值}}，例如：处理失败：{{lastError.message}}' },
    { key: 'title', label: '弹窗标题', type: 'text', defaultValue: 'Mixed-RPA 告警', showWhen: c => c.method === 'popup' },
    { key: 'path', label: '日志文件路径', type: 'text', defaultValue: './alerts.log', showWhen: c => c.method === 'log' },
    { key: 'url', label: 'Webhook URL', type: 'text', placeholder: '飞书/企业微信/钉钉 机器人地址', showWhen: c => c.method === 'http' },
    { key: 'timeoutSeconds', label: '超时(秒)', type: 'number', defaultValue: 10, showWhen: c => c.method === 'http' },
    { key: 'includeVariables', label: '附带工作流变量', type: 'checkbox', defaultValue: false, hint: 'Webhook 请求体会包含所有工作流变量，方便调试', showWhen: c => c.method === 'http' },
  ],
};

// ============================================================
// 窗口管理 window_action
// ============================================================
const windowActionSchema: NodeSchema = {
  type: 'window_action',
  label: '窗口管理（仅 Windows）',
  fields: [
    { key: 'title', label: '窗口标题关键词', type: 'text', placeholder: 'Chrome 或 记事本 或 微信', hint: '模糊匹配，窗口标题中包含此关键词的会被选中' },
    { key: 'index', label: '第几个匹配', type: 'number', defaultValue: 0, hint: '0 = 第 1 个，1 = 第 2 个' },
    { key: 'action', label: '动作', type: 'select', options: [
      { label: '激活窗口（前台显示）', value: 'activate' },
      { label: '最小化', value: 'minimize' },
      { label: '最大化', value: 'maximize' },
      { label: '关闭窗口', value: 'close' },
      { label: '置顶（始终在最前）', value: 'topmost' },
    ], defaultValue: 'activate' },
  ],
};

// ============================================================
// 快照 snapshot
// ============================================================
const snapshotSchema: NodeSchema = {
  type: 'snapshot',
  label: '快照',
  fields: [
    { key: 'note', label: '备注', type: 'text', placeholder: '例如：登录成功后保存状态', hint: '保存当前工作流的执行状态（变量、进度等），便于调试和恢复' },
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'snapshotId', hint: '快照 ID 存入此变量' },
  ],
};

// ============================================================
// 视觉节点公共字段生成器
// ============================================================
function buildVisionActionFields(includeStrategies: boolean, includeDom: boolean, includeOcr: boolean, includeOrb: boolean, defaultAction: string) {
  const fields: FieldSchema[] = [];

  // 动作类型
  fields.push({
    key: 'action', label: '定位后动作', type: 'select',
    hint: '定位成功后要执行的操作（通过 Windows API 系统鼠标模拟真实操作，可绕过网页反检测）。locate 只定位不操作，extract 提取文字信息',
    options: [
      { label: '🎯 仅定位（不操作）', value: 'locate' },
      { label: '👆 系统鼠标点击', value: 'click' },
      { label: '🖱 系统鼠标悬停', value: 'hover' },
      { label: '✋ 系统鼠标拖拽/滑动', value: 'drag' },
      { label: '📝 提取信息', value: 'extract' },
      { label: '什么都不做', value: 'none' },
    ],
    defaultValue: defaultAction,
  });

  // ROI 搜索范围
  fields.push(
    { key: 'roiMode', label: '搜索范围', type: 'select', hint: '在屏幕哪个区域内查找目标', options: [
      { label: '指定窗口内', value: 'window' },
      { label: '全屏', value: 'screen' },
      { label: '全局（多屏）', value: 'global' },
      { label: '以 DOM 元素为锚点', value: 'dom_anchor' },
    ], defaultValue: 'window' },
    { key: 'globalSearch', label: '全局搜索', type: 'checkbox', hint: '忽略 ROI 限制，在全屏幕搜索（慢但范围大）', defaultValue: false, showWhen: c => c.roiMode !== 'global' },
  );

  // 窗口配置（window 模式）
  fields.push(
    { key: 'window', label: '目标窗口 (JSON)', type: 'textarea', placeholder: '{"title": "Chrome"}', hint: '指定要搜索的窗口，一般留空（自动使用当前浏览器窗口）', showWhen: c => c.roiMode === 'window' },
  );

  // ROI 区域
  fields.push(
    { key: 'roi', label: 'ROI 区域 (JSON)', type: 'textarea', placeholder: '{"x": 100, "y": 100, "width": 800, "height": 600}', hint: '限定搜索的矩形区域。坐标为相对 ROI 起点的偏移，一般留空表示整个窗口/屏幕', showWhen: c => c.roiMode === 'screen' || c.roiMode === 'dom_anchor' },
    { key: 'domAnchor', label: 'DOM 锚点 (JSON)', type: 'textarea', placeholder: '{"selector": ".container"}', hint: '以某个 DOM 元素的位置作为锚点，再配合 ROI 偏移确定搜索区', showWhen: c => c.roiMode === 'dom_anchor' },
  );

  // 策略配置
  if (includeStrategies) {
    fields.push({
      key: 'strategies', label: '定位策略 (JSON 数组)', type: 'textarea',
      placeholder: '[{"type": "dom", "enabled": true}, {"type": "ocr", "enabled": true}]',
      hint: '按顺序尝试的定位策略数组。每个策略可配置：type(dom/ocr/orb)、enabled、outputVariable、continueOnSuccess、usePreviousMatchAsRoi、sortStrategy',
    });
    fields.push({
      key: 'visionOrder', label: '视觉策略顺序', type: 'select', hint: 'DOM 策略失败时，视觉策略的尝试顺序', options: [
        { label: 'OCR → ORB（推荐文字优先）', value: '["ocr","orb"]' },
        { label: 'ORB → OCR（推荐图像优先）', value: '["orb","ocr"]' },
        { label: '仅 OCR', value: '["ocr"]' },
        { label: '仅 ORB', value: '["orb"]' },
      ], defaultValue: '["ocr","orb"]',
    });
  }

  // DOM 配置
  if (includeDom) {
    fields.push(
      { key: 'dom', label: 'DOM 参数 (JSON)', type: 'textarea', placeholder: '{"selector": "#submit-btn", "index": 0}', hint: 'CSS 选择器配置。Chrome 右键元素 → 检查 → 右键高亮行 → Copy → Copy selector' },
    );
  }

  // OCR 配置
  if (includeOcr) {
    fields.push(
      { key: 'ocrParam', label: 'OCR 参数 (JSON)', type: 'textarea',
        placeholder: '{"targetText": "登录", "matchMode": "contains", "language": "ch", "resultIndex": 0}',
        hint: 'OCR 文字识别参数：targetText(目标文字)、matchMode(exact/contains/regex)、language(ch/en)、resultIndex(第几个匹配)、minConfidence(最低置信度0-1)' },
    );
  }

  // ORB 配置
  if (includeOrb) {
    fields.push(
      { key: 'orbParam', label: 'ORB 参数 (JSON)', type: 'textarea',
        placeholder: '{"templateBase64": "base64图片...", "threshold": 0.7, "resultIndex": 0}',
        hint: 'ORB 图像匹配参数：assetId(资源库图片ID) 或 templateBase64(图片Base64)、threshold(匹配阈值0.5-0.9，越低越宽松)、minMatches(最少匹配点)、resultIndex(第几个匹配)' },
    );
  }

  // 通用视觉设置
  fields.push(
    { key: 'excludeRois', label: '排除区域 (JSON 数组)', type: 'textarea', placeholder: '[{"x":0,"y":0,"width":100,"height":50}]', hint: '搜索时排除的区域列表，避免误匹配' },
    { key: 'preprocess', label: '图像预处理 (JSON)', type: 'textarea', placeholder: '{"scale": 2.0, "grayscale": false}', hint: '截图预处理参数：scale(缩放倍率)、grayscale(转灰度)、threshold(二值化阈值)。一般留空' },
    { key: 'sortStrategy', label: '多结果排序', type: 'select', options: [
      { label: '从上到下（推荐）', value: 'top_down' },
      { label: '从左到右', value: 'left_right' },
      { label: '靠近中心优先', value: 'center' },
    ], defaultValue: 'top_down', hint: '匹配到多个结果时，按什么顺序选择' },
    { key: 'annotate', label: '保存调试截图', type: 'checkbox', hint: '保存标注了匹配结果的截图，便于调试（会略微降低性能）', defaultValue: false },
    { key: 'adaptiveVision', label: '自适应视觉', type: 'checkbox', hint: '自动调整阈值和参数，提高匹配成功率（推荐开启）', defaultValue: true },
  );

  // 动作参数（click/hover/drag）
  fields.push(
    { key: 'clickOffsetX', label: '点击偏移 X(像素)', type: 'number', defaultValue: 0, hint: '定位后点击位置相对中心点的水平偏移', showWhen: c => c.action === 'click' || c.action === 'drag' },
    { key: 'clickOffsetY', label: '点击偏移 Y(像素)', type: 'number', defaultValue: 0, hint: '定位后点击位置相对中心点的垂直偏移', showWhen: c => c.action === 'click' || c.action === 'drag' },
    { key: 'mouseCurve', label: '鼠标曲线移动', type: 'checkbox', hint: '鼠标沿曲线移动到目标，更像真人（防检测）', defaultValue: true, showWhen: c => c.action === 'click' || c.action === 'hover' || c.action === 'drag' },
    { key: 'randomDelay', label: '随机点击延迟', type: 'checkbox', hint: '移动到目标后随机等待一小段时间再点击（防检测）', defaultValue: true, showWhen: c => c.action === 'click' },
    { key: 'pressDurationMinMs', label: '按下最小时长(毫秒)', type: 'number', defaultValue: 35, hint: '鼠标按下的最小时长，真人一般 35-130ms', showWhen: c => c.action === 'click' || c.action === 'drag' },
    { key: 'pressDurationMaxMs', label: '按下最大时长(毫秒)', type: 'number', defaultValue: 130, hint: '鼠标按下的最大时长', showWhen: c => c.action === 'click' || c.action === 'drag' },
    { key: 'hoverDurationMs', label: '悬停时长(毫秒)', type: 'number', defaultValue: 500, hint: '鼠标悬停在目标上的时间', showWhen: c => c.action === 'hover' },
    { key: 'endX', label: '拖拽终点 X(像素)', type: 'number', defaultValue: 0, hint: '拖拽终点的绝对屏幕坐标 X，或用 deltaX 设定相对偏移', showWhen: c => c.action === 'drag' },
    { key: 'endY', label: '拖拽终点 Y(像素)', type: 'number', defaultValue: 0, hint: '拖拽终点的绝对屏幕坐标 Y', showWhen: c => c.action === 'drag' },
    { key: 'deltaX', label: '拖拽水平偏移(像素)', type: 'number', defaultValue: 100, hint: '相对当前位置的水平偏移，正数=向右，负数=向左', showWhen: c => c.action === 'drag' },
    { key: 'deltaY', label: '拖拽垂直偏移(像素)', type: 'number', defaultValue: 0, hint: '相对当前位置的垂直偏移，正数=向下，负数=向上', showWhen: c => c.action === 'drag' },
    { key: 'dragDurationMs', label: '拖拽时长(毫秒)', type: 'number', defaultValue: 800, hint: '整个拖拽动作的持续时间，值越大越慢', showWhen: c => c.action === 'drag' },
    { key: 'targetSelector', label: '拖拽目标 CSS 选择器', type: 'text', placeholder: '#target-element', hint: 'DOM 策略下，拖拽到的目标元素选择器', showWhen: c => c.action === 'drag' && includeDom },
    { key: 'targetIndex', label: '目标第几个匹配', type: 'number', defaultValue: 0, showWhen: c => c.action === 'drag' && includeDom },
  );

  // 输出
  fields.push(
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'visionResult', hint: '定位结果（含坐标、匹配信息）存入此变量' },
    { key: 'preActionDelay', label: '前置延时配置', type: 'textarea', placeholder: '{"enabled": true, "minMs": 200, "maxMs": 500}', hint: '执行动作前的随机延时，模拟人类行为（防检测）。也可填行为档案名：quick 或 stealth', showWhen: c => c.action !== 'none' && c.action !== 'locate' && c.action !== 'extract' },
  );

  return fields;
}

// ============================================================
// 混合定位 vision_action
// ============================================================
const visionActionSchema: NodeSchema = {
  type: 'vision_action',
  label: '混合定位',
  fields: buildVisionActionFields(true, true, true, true, 'click'),
};

// ============================================================
// DOM 定位 dom_locate
// ============================================================
const domLocateSchema: NodeSchema = {
  type: 'dom_locate',
  label: 'DOM定位',
  fields: buildVisionActionFields(false, true, false, false, 'locate'),
};

// ============================================================
// OCR 定位 ocr_locate
// ============================================================
const ocrLocateSchema: NodeSchema = {
  type: 'ocr_locate',
  label: 'OCR定位',
  fields: buildVisionActionFields(false, false, true, false, 'locate'),
};

// ============================================================
// ORB 定位 orb_locate
// ============================================================
const orbLocateSchema: NodeSchema = {
  type: 'orb_locate',
  label: 'ORB定位',
  fields: buildVisionActionFields(false, false, false, true, 'locate'),
};

// ============================================================
// 桌面视觉操作 desktop_action
// ============================================================
const desktopActionSchema: NodeSchema = {
  type: 'desktop_action',
  label: '桌面视觉操作',
  fields: buildVisionActionFields(true, false, true, true, 'click'),
};

// ============================================================
// 鼠标操作 mouse_action（纯坐标，不依赖视觉识别）
// ============================================================
const mouseActionSchema: NodeSchema = {
  type: 'mouse_action',
  label: '鼠标操作',
  fields: [
    { key: 'note', label: '备注说明', type: 'text', placeholder: '例如：点击确定按钮', hint: '仅用于标注此节点的作用' },
    // ---------- 动作类型 ----------
    { key: 'action', label: '鼠标动作', type: 'select', options: [
      { label: '👆 单击', value: 'click' },
      { label: '👆👆 双击', value: 'double_click' },
      { label: '⏱ 长按（按下不松开）', value: 'press_hold' },
      { label: '⬆ 松开（按下后松开）', value: 'release' },
      { label: '🖱 悬停（移动到位置）', value: 'hover' },
      { label: '📜 滚轮滚动', value: 'scroll_wheel' },
    ], defaultValue: 'click', hint: '一个节点只做一件事，多动作请串联多个节点' },

    // ---------- 坐标 ----------
    { key: 'clickAtX', label: '屏幕坐标 X (像素)', type: 'number', defaultValue: 0,
      hint: '目标位置的屏幕绝对X坐标，可用工具栏「获取坐标」按钮拾取',
      showWhen: c => { const a = c.action || 'click'; return ['click', 'double_click', 'press_hold', 'release', 'hover'].includes(a); } },
    { key: 'clickAtY', label: '屏幕坐标 Y (像素)', type: 'number', defaultValue: 0,
      hint: '目标位置的屏幕绝对Y坐标，可用工具栏「获取坐标」按钮拾取',
      showWhen: c => { const a = c.action || 'click'; return ['click', 'double_click', 'press_hold', 'release', 'hover'].includes(a); } },
    { key: 'coordMode', label: '坐标来源', type: 'select', options: [
      { label: '使用上方指定的 clickAtX/Y（推荐）', value: 'explicit' },
      { label: '前一个视觉/OCR/DOM节点的识别结果', value: 'previous' },
      { label: '当前鼠标位置（不移动）', value: 'cursor' },
    ], defaultValue: 'explicit',
      showWhen: c => { const a = c.action || 'click'; return ['click', 'double_click', 'press_hold', 'release', 'hover', 'scroll_wheel'].includes(a); } },

    // ---------- 按键选择 ----------
    { key: 'mouseButton', label: '鼠标按键', type: 'select', options: [
      { label: '左键 (Left)', value: 'left' },
      { label: '中键 (Middle)', value: 'middle' },
      { label: '右键 (Right)', value: 'right' },
    ], defaultValue: 'left',
      showWhen: c => { const a = c.action || 'click'; return ['click', 'double_click', 'press_hold', 'release'].includes(a); } },

    // ---------- 单击/双击次数 ----------
    { key: 'clickCount', label: '点击次数', type: 'number', defaultValue: 1,
      hint: '默认1=单击，2=双击。双击建议用上方「双击」动作更准确。长按/悬停此参数无效',
      showWhen: c => (c.action || 'click') === 'click' },

    // ---------- 长按时长 ----------
    { key: 'holdDurationMs', label: '按下时长(毫秒)', type: 'number', defaultValue: 1000,
      hint: '长按模式下：按下指定时间后自动松开。1000=1秒。release动作不需要此项',
      showWhen: c => (c.action || '') === 'press_hold' },

    // ---------- 悬停时长 ----------
    { key: 'hoverDurationMs', label: '悬停停留(毫秒)', type: 'number', defaultValue: 500,
      hint: '悬停模式下：移动到目标后停留指定时间。0=移动过去立即返回',
      showWhen: c => (c.action || '') === 'hover' },

    // ---------- 滚轮 ----------
    { key: 'wheelDeltaY', label: '滚轮纵向滚动(格数)', type: 'number', defaultValue: -3,
      hint: '正数=向下滚，负数=向上滚。1格=120像素(WHEEL_DELTA)。默认-3=360像素≈1/3屏',
      showWhen: c => (c.action || '') === 'scroll_wheel' },
    { key: 'wheelDeltaX', label: '滚轮横向滚动(格数)', type: 'number', defaultValue: 0,
      hint: '正数=向右，负数=向左，大部分场景为0',
      showWhen: c => (c.action || '') === 'scroll_wheel' },
    { key: 'scrollAtX', label: '滚动前移动到 X', type: 'number',
      hint: '（可选）滚轮前将鼠标移动到此屏幕坐标。配合 coordMode=explicit 使用',
      showWhen: c => (c.action || '') === 'scroll_wheel' && (c.coordMode || 'explicit') === 'explicit' },
    { key: 'scrollAtY', label: '滚动前移动到 Y', type: 'number',
      hint: '（可选）与 scrollAtX 配合使用',
      showWhen: c => (c.action || '') === 'scroll_wheel' && (c.coordMode || 'explicit') === 'explicit' },

    // ---------- 系统鼠标通用参数 ----------
    { key: 'clickOffsetX', label: '点击偏移 X(像素)', type: 'number', defaultValue: 0,
      hint: '相对目标坐标的水平偏移，正数向右',
      showWhen: c => { const a = c.action || 'click'; return ['click', 'double_click', 'press_hold', 'release', 'hover'].includes(a); } },
    { key: 'clickOffsetY', label: '点击偏移 Y(像素)', type: 'number', defaultValue: 0,
      hint: '相对目标坐标的垂直偏移，正数向下',
      showWhen: c => { const a = c.action || 'click'; return ['click', 'double_click', 'press_hold', 'release', 'hover'].includes(a); } },
    { key: 'mouseCurve', label: '鼠标曲线移动', type: 'checkbox', defaultValue: true,
      hint: '勾选则模拟真人曲线移动，不勾则直线瞬移。防检测场景建议开启',
      showWhen: c => { const a = c.action || 'click'; return ['click', 'double_click', 'press_hold', 'release', 'hover', 'scroll_wheel'].includes(a); } },
    { key: 'randomDelay', label: '点击前随机延时', type: 'checkbox', defaultValue: true,
      hint: '移动到目标后随机等待 30-180ms 再点击，更像真人',
      showWhen: c => { const a = c.action || 'click'; return ['click', 'double_click'].includes(a); } },
    { key: 'pressDurationMinMs', label: '按下最小时长(毫秒)', type: 'number', defaultValue: 35,
      hint: '鼠标按下的最短持续时间（真人单击一般 35-130ms）',
      showWhen: c => { const a = c.action || 'click'; return ['click', 'double_click'].includes(a); } },
    { key: 'pressDurationMaxMs', label: '按下最大时长(毫秒)', type: 'number', defaultValue: 130,
      hint: '鼠标按下的最大持续时间',
      showWhen: c => { const a = c.action || 'click'; return ['click', 'double_click'].includes(a); } },

    // ---------- 输出变量 ----------
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'mouseResult',
      hint: '执行结果（实际坐标、按键等信息）存入此变量' },

    // ---------- 前置延时 ----------
    { key: 'preActionDelay', label: '前置延时配置', type: 'textarea',
      placeholder: '{"enabled": true, "minMs": 200, "maxMs": 500}',
      hint: '执行动作前的随机延时，模拟人类行为。也可填行为档案名：quick 或 stealth' },
  ],
};

const keyboardActionSchema: NodeSchema = {
  type: 'keyboard_action',
  label: '键盘输入',
  fields: [
    { key: 'note', label: '备注说明', type: 'text', placeholder: '例如：在搜索框输入关键词', hint: '仅用于标注此节点的作用' },
    { key: 'action', label: '键盘动作', type: 'select', options: [
      { label: '⌨️ 输入文字', value: 'input' },
      { label: '⌨️ 按下特殊按键', value: 'key' },
    ], defaultValue: 'input', hint: 'input=模拟打字逐字输入 text；key=按一次指定按键（回车/退格/Tab/Esc 等）' },
    { key: 'text', label: '输入内容', type: 'textarea', defaultValue: '',
      hint: '要输入的文字（支持 {{变量}} 插值）。输入发生在当前焦点位置，可配合鼠标点击节点先聚焦文本框。注意：系统录制因输入法（IME）限制只能记录按键序列（拼音+空格），无法获取上屏后的中文原文，生成的文本为拼音流，可在此手动改为中文',
      showWhen: c => (c.action || 'input') === 'input' },
    { key: 'key', label: '按键', type: 'select', options: [
      { label: '回车 Enter', value: 'enter' },
      { label: '退格 Backspace', value: 'backspace' },
      { label: '删除 Delete', value: 'delete' },
      { label: '制表 Tab', value: 'tab' },
      { label: '取消 Esc', value: 'esc' },
      { label: '空格 Space', value: 'space' },
      { label: '上箭头 Up', value: 'up' },
      { label: '下箭头 Down', value: 'down' },
      { label: '左箭头 Left', value: 'left' },
      { label: '右箭头 Right', value: 'right' },
      { label: '主页 Home', value: 'home' },
      { label: '结尾 End', value: 'end' },
    ], defaultValue: 'enter',
      showWhen: c => (c.action || 'input') === 'key' },
    { key: 'intervalMinMs', label: '最小按键间隔(毫秒)', type: 'number', defaultValue: 20,
      hint: '模拟真人打字：每个字符之间的随机间隔下限',
      showWhen: c => (c.action || 'input') === 'input' },
    { key: 'intervalMaxMs', label: '最大按键间隔(毫秒)', type: 'number', defaultValue: 80,
      hint: '每个字符之间的随机间隔上限',
      showWhen: c => (c.action || 'input') === 'input' },
    { key: 'outputVariable', label: '输出变量名', type: 'text', defaultValue: 'keyResult',
      hint: '执行结果（输入内容/按键）存入此变量' },
  ],
};

// ============================================================
// 导出所有 schemas
// ============================================================
export const NODE_SCHEMAS: Record<string, NodeSchema> = {
  start: startSchema,
  browser_action: browserActionSchema,
  mouse_action: mouseActionSchema,
  keyboard_action: keyboardActionSchema,
  delay: delaySchema,
  set_variable: setVariableSchema,
  condition: conditionSchema,
  loop: loopSchema,
  foreach: foreachSchema,
  parallel: parallelSchema,
  subworkflow: subworkflowSchema,
  csv_load: csvLoadSchema,
  log: logSchema,
  clipboard: clipboardSchema,
  file_read: fileReadSchema,
  file_write: fileWriteSchema,
  http_request: httpRequestSchema,
  js_script: jsScriptSchema,
  python_script: pythonScriptSchema,
  advanced_wait: advancedWaitSchema,
  alert: alertSchema,
  window_action: windowActionSchema,
  snapshot: snapshotSchema,
  vision_action: visionActionSchema,
  dom_locate: domLocateSchema,
  ocr_locate: ocrLocateSchema,
  orb_locate: orbLocateSchema,
  desktop_action: desktopActionSchema,
};

export function getSchema(nodeType: string): NodeSchema | undefined {
  return NODE_SCHEMAS[nodeType];
}
