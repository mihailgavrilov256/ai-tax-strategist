import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "query_history",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("query", sa.String(length=1000), nullable=False),
        sa.Column("top_k", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("model", sa.String(length=100), nullable=False, server_default="bm25-retriever-v1"),
        sa.Column("results_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_query_history_query", "query_history", ["query"])


def downgrade() -> None:
    op.drop_index("ix_query_history_query", table_name="query_history")
    op.drop_table("query_history")
