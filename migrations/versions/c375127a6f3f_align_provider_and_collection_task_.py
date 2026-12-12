
"""Align provider and collection task schema

Revision ID: c375127a6f3f
Revises: 3b16194acc3d
Create Date: 2026-12-08 09:17:41.432461
"""

from alembic import op
import sqlalchemy as sa


revision = 'c375127a6f3f'
down_revision = '3b16194acc3d'
branch_labels = None
depends_on = None


def upgrade():

    # 1. Create the new collection_providers table
    op.create_table(
        'collection_providers',

        sa.Column('id', sa.Integer(), primary_key=True),

        sa.Column(
            'user_id',
            sa.Integer(),
            sa.ForeignKey('users.id'),
            nullable=False,
            unique=True
        ),

        sa.Column('company_name', sa.String(150), nullable=False),
        sa.Column('phone', sa.String(30), nullable=False),
        sa.Column('service_area', sa.String(255), nullable=False),
        sa.Column('address', sa.String(255), nullable=True),

        sa.Column(
            'approved',
            sa.Boolean(),
            nullable=False,
            server_default=sa.text('false')
        ),

        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            nullable=True
        ),

        sa.Column('latitude', sa.Float(), nullable=True),
        sa.Column('longitude', sa.Float(), nullable=True),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('email', sa.String(120), nullable=True),
        sa.Column('operating_hours', sa.String(150), nullable=True)
    )

    # 2. Remove the old provider_id foreign key
    #    (collection_tasks currently references providers.id)
    inspector = sa.inspect(op.get_bind())

    for fk in inspector.get_foreign_keys('collection_tasks'):
        if fk['constrained_columns'] == ['provider_id']:
            op.drop_constraint(
                fk['name'],
                'collection_tasks',
                type_='foreignkey'
            )

    # 3. Link collection_tasks.provider_id to collection_providers.id
    op.create_foreign_key(
        'fk_collection_tasks_collection_provider',
        'collection_tasks',
        'collection_providers',
        ['provider_id'],
        ['id']
    )

    # 4. Add the missing completed_at field
    op.add_column(
        'collection_tasks',
        sa.Column(
            'completed_at',
            sa.DateTime(timezone=True),
            nullable=True
        )
    )

    # 5. Make assigned_by required
    #    Your current database has this column, but it allows NULL.
    op.alter_column(
        'collection_tasks',
        'assigned_by',
        existing_type=sa.Integer(),
        nullable=False
    )

    # 6. Link assigned_by to the administrator in users
    op.create_foreign_key(
        'fk_collection_tasks_assigned_by_users',
        'collection_tasks',
        'users',
        ['assigned_by'],
        ['id']
    )

    # 7. Ensure one collection task per complaint
    op.create_unique_constraint(
        'uq_collection_tasks_complaint_id',
        'collection_tasks',
        ['complaint_id']
    )

    # 8. Match the current model's status field length
    op.alter_column(
        'collection_tasks',
        'status',
        existing_type=sa.String(length=30),
        type_=sa.String(length=40),
        existing_nullable=False
    )


def downgrade():

    # Reverse the unique constraint
    op.drop_constraint(
        'uq_collection_tasks_complaint_id',
        'collection_tasks',
        type_='unique'
    )

    # Remove the assigned_by foreign key
    op.drop_constraint(
        'fk_collection_tasks_assigned_by_users',
        'collection_tasks',
        type_='foreignkey'
    )

    # Remove the new provider foreign key
    op.drop_constraint(
        'fk_collection_tasks_collection_provider',
        'collection_tasks',
        type_='foreignkey'
    )

    # Restore the old provider relationship
    op.create_foreign_key(
        'collection_tasks_provider_id_fkey',
        'collection_tasks',
        'providers',
        ['provider_id'],
        ['id']
    )

    # Restore assigned_by nullable setting
    op.alter_column(
        'collection_tasks',
        'assigned_by',
        existing_type=sa.Integer(),
        nullable=True
    )

    # Restore original status length
    op.alter_column(
        'collection_tasks',
        'status',
        existing_type=sa.String(length=40),
        type_=sa.String(length=30),
        existing_nullable=False
    )

    # Remove completed_at
    op.drop_column('collection_tasks', 'completed_at')

    # Remove the new provider table
    op.drop_table('collection_providers')
