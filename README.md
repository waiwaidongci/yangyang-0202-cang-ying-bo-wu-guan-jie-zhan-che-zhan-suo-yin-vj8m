# 藏影 · 博物馆借展撤展索引

为借展陈列提供增量索引与展品撤回后的安全回滚。

江岸城市博物馆西翼展务组管理借展展品。借展协议和展签变更进入倒排索引，公众终端获取当前展签。

馆员按来件号码入账，隔离无效日期或未知展品，构建连续水位索引后由值班馆长签发。出借方撤展与索引代分开登记。无论查找、打开详情或切回旧代，服务均重新核对闭馆、借展截止和撤展通知。

## 快速启动

```sh
python3 -m app seed
python3 -m app demo
python3 -m unittest -q
docker compose up -d --build --wait
```

HTTP 网关默认监听本机 `19721` 端口，`GET /health` 可检查就绪。开发演示账号分别为 viewer、operator、admin，口令为对应角色加 `-demo`。正式启动前设置 `SERVICE_SECRET` 及三个角色的独立密码。

`POST /session` 提交角色和口令，返回短期签名令牌。调用 `POST /commands/<name>` 时发送 JSON 请求和 Bearer 令牌。CLI 使用 `python3 -m app call <name> --body '{}' --role <role>` 调同一业务指令。随时可用 `python3 -m app commands --role operator` 查看操作列表。

## 业务指令

| 指令 | 最低角色 |
| --- | --- |
| `register-room` | admin |
| `register-loan` | admin |
| `close-gallery` | operator |
| `room-schedule` | viewer |
| `loans-by-lender` | operator |
| `receive-bulletin` | operator |
| `resolve-quarantine` | admin |
| `inspect-watermark` | operator |
| `build-generation` | operator |
| `publish-generation` | admin |
| `generation-report` | operator |
| `withdraw-object` | admin |
| `restore-previous-display` | admin |
| `check-display-rights` | operator |
| `revert-history` | operator |
| `withdrawal-history` | operator |
| `search-exhibition` | viewer |
| `exhibition-card` | viewer |
| `room-guide` | viewer |
| `related-cards` | viewer |
| `verify-tour-sheet` | viewer |
| `display-coverage` | viewer |

具体字段以及故障恢复参见 [业务操作](docs/museum-lending.md)。

## 目录结构

```text
app.py               HTTP 服务和命令行入口
domain/              业务模型、规则和版本状态
  schema.sql         初始业务表
  migrations/       按顺序安装的业务数据约束
  loans.py  借展与馆室台账
  wire.py  变更流水与隔离
  generation.py  增量倒排发布
  withdrawal.py  独立撤展与回滚
  display.py  在线展签检索
  commands.py       HTTP 与 CLI 指令映射及角色
  seed.py           样例播种和终端业务演示
runtime/            标准库 HTTP、鉴权、SQLite 连接和后台服务
fixtures/           演示场景的业务输入
tests/              独立 SQLite 测试和领域断言
docs/               业务操作、角色、恢复、持久化和接口说明
Dockerfile          Python 3.11.2 镜像
docker-compose.yml  网关、API、后台任务、快照与审计
data/               本地运行时生成的 SQLite WAL 数据
```

## 运行条件

Python 3.11.2 标准库，SQLite WAL，Docker。运行命令前无需安装依赖。容器通过命名卷共同使用 SQLite 数据库，快照任务生成单独的可恢复副本。

项目采用 MIT 许可证。
