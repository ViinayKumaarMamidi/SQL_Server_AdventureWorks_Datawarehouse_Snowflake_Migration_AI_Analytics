-- TABLE ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_CONCEPTS
-- Exported from ADVENTUREWORKS_REPORTING

create or replace TABLE ADVENTUREWORKS_REPORTING.ONTOLOGY.ONTOLOGY_CONCEPTS (
	CONCEPT_ID VARCHAR(16777216) NOT NULL,
	CONCEPT_NAME VARCHAR(16777216) NOT NULL,
	KIND VARCHAR(16777216) NOT NULL,
	DOMAIN VARCHAR(16777216) NOT NULL,
	DEFINITION VARCHAR(16777216) NOT NULL,
	FORMULA VARCHAR(16777216),
	SYNONYMS ARRAY,
	STATUS VARCHAR(16777216) NOT NULL DEFAULT 'APPROVED',
	OWNER VARCHAR(16777216) DEFAULT 'AdventureWorks Data Stewards',
	primary key (CONCEPT_ID)
)COMMENT='The table contains records defining ontology concepts used in a knowledge model. Each entry represents a single concept and covers its identity and naming, classification and domain information, descriptive definition and optional calculation logic, alternative terms, and lifecycle ownership and status details.'
;
