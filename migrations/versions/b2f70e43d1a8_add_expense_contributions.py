"""Track multiple payers for a shared expense.

Revision ID: b2f70e43d1a8
Revises: 27e90f6726f4
"""
from alembic import op
import sqlalchemy as sa

revision = 'b2f70e43d1a8'
down_revision = '27e90f6726f4'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'expense_contributions',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('expense_id', sa.Uuid(), sa.ForeignKey('expenses.id'), nullable=False),
        sa.Column('member_id', sa.Uuid(), sa.ForeignKey('group_members.id'), nullable=False),
        sa.Column('amount', sa.Numeric(12, 2), nullable=False),
        sa.CheckConstraint('amount > 0', name='ck_expense_contributions_positive'),
        sa.UniqueConstraint('expense_id', 'member_id', name='uq_expense_contributions_expense_member'),
    )
    op.create_index('ix_expense_contributions_expense_id', 'expense_contributions', ['expense_id'])
    op.create_index('ix_expense_contributions_member_id', 'expense_contributions', ['member_id'])


def downgrade():
    connection = op.get_bind()
    if connection.execute(sa.text('SELECT 1 FROM expense_contributions LIMIT 1')).first():
        raise RuntimeError('Cannot downgrade while expense contributions exist')
    op.drop_index('ix_expense_contributions_member_id', table_name='expense_contributions')
    op.drop_index('ix_expense_contributions_expense_id', table_name='expense_contributions')
    op.drop_table('expense_contributions')
