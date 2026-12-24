"""轻量结构迁移：用代码保证 MySQL 侧索引就绪（v0 不引入迁移工具）。

所有函数都要求幂等：可重复调用、已存在时不报错、不重复执行 DDL。
注意：ORM 表名为单数（card / tag / card_tag），与模型定义保持一致。
"""

import sqlalchemy as sa


def ensure_fulltext_index(engine: sa.Engine) -> None:
    """幂等地为 card.content 建立 ngram 全文索引（ngram 支持中文按字检索）。

    实现：先查 information_schema.STATISTICS 判断当前库的 card 表是否已有
    FULLTEXT 索引，没有才执行 ALTER TABLE，因此可安全重复调用；
    card 表尚不存在时直接跳过（建表由 Base.metadata.create_all 负责）。
    """

    with engine.connect() as conn:
        schema = conn.execute(sa.text("SELECT DATABASE()")).scalar_one()

        table_exists = conn.execute(
            sa.text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE table_schema = :schema AND table_name = 'card'"
            ),
            {"schema": schema},
        ).scalar_one()
        if not table_exists:
            # 表都没建，无从建索引；等建表后在 lifespan 里再次调用即可
            return

        already = conn.execute(
            sa.text(
                "SELECT COUNT(*) FROM information_schema.STATISTICS "
                "WHERE table_schema = :schema AND table_name = 'card' "
                "AND index_type = 'FULLTEXT'"
            ),
            {"schema": schema},
        ).scalar_one()
        if already:
            return

        conn.execute(
            sa.text(
                "ALTER TABLE card ADD FULLTEXT INDEX ft_content (content) "
                "WITH PARSER ngram"
            )
        )
        conn.commit()


def ensure_card_category(engine: sa.Engine) -> None:
    """幂等地为 card 表补 category 列（大学生活归档分类）。

    create_all 不会给已存在的表加列，老库需要这条 ALTER；新库由建表覆盖。
    """

    with engine.connect() as conn:
        schema = conn.execute(sa.text("SELECT DATABASE()")).scalar_one()
        table_exists = conn.execute(
            sa.text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE table_schema = :schema AND table_name = 'card'"
            ),
            {"schema": schema},
        ).scalar_one()
        if not table_exists:
            return
        exists = conn.execute(
            sa.text(
                "SELECT COUNT(*) FROM information_schema.COLUMNS "
                "WHERE table_schema = :schema AND table_name = 'card' "
                "AND column_name = 'category'"
            ),
            {"schema": schema},
        ).scalar_one()
        if exists:
            return
        conn.execute(
            sa.text(
                "ALTER TABLE card ADD COLUMN category VARCHAR(16) NULL "
                "COMMENT '大学生活归档分类: course/competition/project/other'"
            )
        )
        conn.commit()


def ensure_conversation_summary(engine: sa.Engine) -> None:
    """幂等地为 conversation 表补 summary 列(M6 会话记忆)。

    create_all 不会给已存在的表加列,因此老库需要这条 ALTER;新库由建表覆盖。
    """

    with engine.connect() as conn:
        schema = conn.execute(sa.text("SELECT DATABASE()")).scalar_one()
        exists = conn.execute(
            sa.text(
                "SELECT COUNT(*) FROM information_schema.COLUMNS "
                "WHERE table_schema = :schema AND table_name = 'conversation' "
                "AND column_name = 'summary'"
            ),
            {"schema": schema},
        ).scalar_one()
        if exists:
            return
        table_exists = conn.execute(
            sa.text(
                "SELECT COUNT(*) FROM information_schema.TABLES "
                "WHERE table_schema = :schema AND table_name = 'conversation'"
            ),
            {"schema": schema},
        ).scalar_one()
        if not table_exists:
            return
        conn.execute(
            sa.text("ALTER TABLE conversation ADD COLUMN summary TEXT NULL")
        )
        conn.commit()


def ensure_portfolio_candidates(engine: sa.Engine) -> None:
    """已有经历保留自由文本草稿；结构化候选从首次生成开始保存。"""
    with engine.begin() as conn:
        columns = sa.inspect(conn).get_columns("portfolio")
        if all(column["name"] != "candidates" for column in columns):
            conn.execute(sa.text("ALTER TABLE portfolio ADD COLUMN candidates JSON NULL"))
        if all(column["name"] != "removed_entries" for column in columns):
            conn.execute(sa.text("ALTER TABLE portfolio ADD COLUMN removed_entries JSON NULL"))


def ensure_conversation_portfolio(engine: sa.Engine) -> None:
    with engine.begin() as conn:
        if all(c["name"] != "portfolio_id" for c in sa.inspect(conn).get_columns("conversation")):
            conn.execute(sa.text("ALTER TABLE conversation ADD COLUMN portfolio_id INTEGER NULL"))
