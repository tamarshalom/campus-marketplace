"""add_fulltext_search_to_listings

Revision ID: 24bde910c8bf
Revises: 0bf719841eda
Create Date: 2025-10-07 23:38:59.598660

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '24bde910c8bf'
down_revision: Union[str, Sequence[str], None] = '0bf719841eda'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add TSVECTOR column to listings table
    op.execute('ALTER TABLE listings ADD COLUMN tsv TSVECTOR;')
    
    # Create trigger function to update TSVECTOR column
    op.execute('''
        CREATE OR REPLACE FUNCTION update_listing_tsv()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.tsv := to_tsvector('english', COALESCE(NEW.title, '') || ' ' || COALESCE(NEW.description, ''));
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    ''')
    
    # Create trigger to automatically update TSVECTOR on insert/update
    op.execute('''
        CREATE TRIGGER update_listing_tsv_trigger
        BEFORE INSERT OR UPDATE OF title, description ON listings
        FOR EACH ROW
        EXECUTE FUNCTION update_listing_tsv();
    ''')
    
    # Update existing records to populate the TSVECTOR column
    op.execute("UPDATE listings SET tsv = to_tsvector('english', COALESCE(title, '') || ' ' || COALESCE(description, '')) WHERE tsv IS NULL;")
    
    # Create GIN index on TSVECTOR column for fast full-text search
    op.execute('CREATE INDEX idx_listings_tsv ON listings USING GIN (tsv);')


def downgrade() -> None:
    """Downgrade schema."""
    # Drop the GIN index
    op.execute('DROP INDEX IF EXISTS idx_listings_tsv;')
    
    # Drop the trigger
    op.execute('DROP TRIGGER IF EXISTS update_listing_tsv_trigger ON listings;')
    
    # Drop the trigger function
    op.execute('DROP FUNCTION IF EXISTS update_listing_tsv();')
    
    # Drop the TSVECTOR column
    op.execute('ALTER TABLE listings DROP COLUMN IF EXISTS tsv;')
