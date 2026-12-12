-- TABLE ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_RELATIONSHIPS
-- Exported from ADVENTUREWORKS_REPORTING

create or replace TABLE ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_RELATIONSHIPS (
	SOURCE_CONCEPT_ID VARCHAR(16777216) NOT NULL,
	RELATIONSHIP_TYPE VARCHAR(16777216) NOT NULL,
	TARGET_CONCEPT_ID VARCHAR(16777216) NOT NULL,
	STATUS VARCHAR(16777216) NOT NULL DEFAULT 'APPROVED',
	primary key (SOURCE_CONCEPT_ID, RELATIONSHIP_TYPE, TARGET_CONCEPT_ID)
)COMMENT='The table contains records of relationships between standardized concepts within an ontology. Each record captures a relationship type connecting a source concept to a target concept, along with the current relationship status.'
;
