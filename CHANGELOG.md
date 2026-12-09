# Changelog

## [1.16.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.15.1...v1.16.0) (2026-12-09)


### Features

* **cern:** add support for CERN ([#241](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/241)) ([bd4d788](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/bd4d788bf8b65749da9022255cd995893befd1ef))

## [1.15.1](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.15.0...v1.15.1) (2026-12-08)


### Bug Fixes

* **mdposit:** fix download urls ([#242](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/242)) ([425d6a4](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/425d6a434521061d75e508de6898d69e9336ea80))

## [1.15.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.14.1...v1.15.0) (2026-12-07)


### Features

* **env.template:** add optional GitHub API key for Tool Harvester ([#238](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/238)) ([13bad71](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/13bad71fed3364633f49b5694d100548db763081))
* **file metadata:** add file metadata for MDDB ([#205](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/205)) ([1c6fdf3](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/1c6fdf36abc24d6b61f283dac3e561b7dca85b4c))

## [1.14.1](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.14.0...v1.14.1) (2026-12-02)


### Bug Fixes

* **dabar:** fix dabar set name ([#233](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/233)) ([52cb5a4](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/52cb5a4d6f34e63185c7c56b90ff3de04527fcc2))

## [1.14.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.13.0...v1.14.0) (2026-12-01)


### Features

* **transform:** ship alembic migrations in the transformer image ([#229](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/229)) ([93b8229](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/93b82290100f089f8a2b77eecd17bab98924d89c))

## [1.13.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.12.3...v1.13.0) (2026-11-30)


### Features

* **filedb sync:** add dag to check for filedb coverage ([#224](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/224)) ([4f38169](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/4f381690dc6d0c27886cebdd1a2866a95275f52c))

## [1.12.3](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.12.2...v1.12.3) (2026-11-25)


### Bug Fixes

* adjust ENV variables for new tool-regitry service in warehouse ([#214](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/214)) ([61a5520](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/61a55201099e5894a6f2bbf14f567a6ccad84302))

## [1.12.2](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.12.1...v1.12.2) (2026-11-25)


### Bug Fixes

* add latest tag to the images ([#221](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/221)) ([c60ceec](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/c60ceecf31951d7e311cd247655e649808769f58))

## [1.12.1](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.12.0...v1.12.1) (2026-11-24)


### Bug Fixes

* **transform:** remove doi leftover in SQL query ([#219](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/219)) ([27b7316](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/27b7316cb130d0a1fd29f7ab50ab79d9e9b1daae))

## [1.12.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.11.0...v1.12.0) (2026-11-23)


### Features

* **sync opensearch:** sync new OpenSearch index directly from datasetdb ([#215](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/215)) ([7b21527](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/7b21527c0d8efd7a47240d2b9cad8a9816b94f86))


### Bug Fixes

* **transform:** handle _record_identifier consistently ([#211](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/211)) ([c91704b](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/c91704b43d8984a031b65f95b97a565ddc7d26e7))

## [1.11.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.10.0...v1.11.0) (2026-11-16)


### Features

* **airflow:** add new DAG to reindex a provider ([#201](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/201)) ([50e295e](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/50e295ec5e1cd6c34fead99d9c06abcf7cb3b57d))
* **filemeta:** addFinBIF ([#203](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/203)) ([5433e5f](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/5433e5f776a05f6c9bb50fc1d54a0ffb9252095a))
* **filemeta:** index DaSCH file metadata ([#199](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/199)) ([800b914](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/800b9143902761e96243e477d487b26b1459f2fc))


### Bug Fixes

* **filedb:** add index for record_identifier ([#167](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/167)) ([4939786](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/4939786547fec2e2d8f15a0306b484139342a2f1))

## [1.10.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.9.0...v1.10.0) (2026-11-02)


### Features

* **add airflow:** rework Celery tasks to DAGs ([#192](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/192)) ([eb4701a](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/eb4701afd9758d1d3f09398efd781c2b6d0ef505))

## [1.9.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.8.0...v1.9.0) (2026-10-08)


### Features

* **alembic:** rewrite DaSCh migration as an alembic migration ([#182](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/182)) ([1d1b2b8](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/1d1b2b8938f1c177c73e92c8f2d6bdbd593d2bcf))
* **deduplication, pgvector:** add deduplication and pgvector ([#188](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/188)) ([b451df9](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/b451df99862675f5379252dd4d04a011e89602c0))

## [1.8.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.7.1...v1.8.0) (2026-10-01)


### Features

* **alembic:** setup alembic migrations ([#163](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/163)) ([1c8a03e](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/1c8a03e7294c4dacdf7dac2a65931635ab03932e))


### Bug Fixes

* add index on harvest_events (harvest_run_id, id) ([#179](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/179)) ([643bb3a](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/643bb3a6f6ca9823037336defaef463366bc3a0e))

## [1.7.1](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.7.0...v1.7.1) (2026-09-11)


### Bug Fixes

* **enqueue batches:** use a cursor based method instead of offset ([#177](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/177)) ([b765004](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/b765004b27a0d9cdd6a85d4d19492661cd3de4ff))

## [1.7.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.6.0...v1.7.0) (2026-09-10)


### Features

* **config:** add Nfdi4earth ([#175](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/175)) ([d67952f](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/d67952f43f86e7ecbfa200d513274f932754ce8e))
* **embeddings:** add support for EGI API ([#172](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/172)) ([a75d71c](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/a75d71cc5e794d61bf277422c9a67f75a429152c))


### Bug Fixes

* **e2e:** set correct OpenSearch port ([#169](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/169)) ([6fe5297](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/6fe5297cd4093c8a8d6d1c3d49e877f80d131a99))

## [1.6.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.5.0...v1.6.0) (2026-07-30)


### Features

* **db:** add EMPIAR repo ([#153](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/153)) ([0c03528](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/0c0352807e33053dc05458d3951596ee97cae2d0))
* **docker:** coordinator expose 50051 from coordinator for easy dev ([#140](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/140)) ([d553c87](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/d553c87fac304c94f17fe23a2c10df7bfcb2c908))
* handle dependent endpoints in the scheduler ([#155](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/155)) ([909d4f0](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/909d4f0aaab36d32a80a48151fd2ba66dc0ed1a7))
* **index:** check if indicated index exists ([#114](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/114)) ([a370e8a](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/a370e8a75a8c7baeb3775aab48b0048c2ea42abf))
* **zenodo:** dynamically fetch Zenodo IDs from HAL data ([#147](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/147)) ([bdb456b](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/bdb456b31fdc65981c58188c40538dc837433c9e))

## [1.5.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.4.0...v1.5.0) (2026-06-15)


### Features

* add eodc set to onedata ([#134](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/134)) ([9734cba](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/9734cbaa1320719106ea5ae8a16670b219aa7a85))

## [1.4.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.3.0...v1.4.0) (2026-06-09)


### Features

* **endpoints:** add DaSCH ([#128](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/128)) ([2c15123](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/2c151233e7e5b95ca26bd28fe09d4ce7c0555111))
* **endpoints:** add MDDB endpoint ([#110](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/110)) ([28ae910](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/28ae91076895ecde312dfb98e6413923746c6392))

## [1.3.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.2.1...v1.3.0) (2026-06-08)


### Features

* **skip embedding calc:** add flag to skip recalculating embeddings ([#109](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/109)) ([b742603](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/b742603a6fb91e99531677cd5399c2d36e770107))

## [1.2.1](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.2.0...v1.2.1) (2026-06-05)


### Bug Fixes

* **docker:** copy uv.lock and use --frozen ([#125](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/125)) ([63f4246](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/63f4246d23b5d974376a2bea1c8928682f79d582))
* **gh ci cd:** cache fastembed model  ([#126](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/126)) ([b6b1c25](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/b6b1c25de9fc338ffe63ba4b4e3cf7c788d92d1b))

## [1.2.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.1.0...v1.2.0) (2026-06-03)


### Features

* enhance docker publish workflow with manual input ([#123](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/123)) ([bc3928c](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/bc3928c7e39be9b7362bc534c0b418c44daa78c5))

## [1.1.0](https://github.com/EOSC-Data-Commons/metadata-warehouse/compare/v1.0.0...v1.1.0) (2026-06-03)


### Features

* add tool registry ([#88](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/88)) ([6d49e54](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/6d49e544c8d97d325409c6f2009fb411b3d81024))
* commitlint gh action ([#118](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/118)) ([a830f7e](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/a830f7e06eee8b2e0f879618db3291f9c8bdf112))
* **precommit:** add check to prevent invalid commit message formats ([#119](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/119)) ([4d8316f](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/4d8316f77f58705fe89d35b1b57391a9f814b6ae))


### Bug Fixes

* **deps:** remove old redis dep ([#111](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/111)) ([3932945](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/3932945d908fb08d2a1d639ec29c17ba7eeef241))

## 1.0.0 (2026-04-28)


### Features

* [[#15](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/15)] sql table design ([#16](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/16)) ([a26f19a](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/a26f19a9eb38c54118be5471f057cb6cc9343122))
* [[#45](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/45)] workflow for a transformation report ([9ecaa2b](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/9ecaa2be1bcb99994f480ab9c590cf887bb060b1))
* add docker volume in `docker-compose.yml` for the search API data, for now mainly to make the conversations logs persistent ([8d97f44](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/8d97f447dcbdbd68e8165ac3dfd47743f32d0dcd))
* add scheduler ([#73](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/73)) ([a39b0db](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/a39b0dbefa6c1235fdab37e4d13b3773d8b42fee))
* flag in scheduler for transforming all harvest_runs ([#93](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/93)) ([b1aeef4](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/b1aeef4ed20aa400209b18bf365385374299c135))
* scheduler works in docker ([#78](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/78)) ([0c60fb8](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/0c60fb8024d86edbcf81f2960afa043a0c8e96cb))
* trigger release gh action ([#96](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/96)) ([ba8cd8b](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/ba8cd8b56570696e822f02247077489b7271b140))


### Bug Fixes

* [[#35](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/35)] use index_name in transformer ([#38](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/38)) ([039c5c3](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/039c5c371eef2e46f972b9fa740c023c75acaabf))
* handle failed harvest_runs ([#80](https://github.com/EOSC-Data-Commons/metadata-warehouse/issues/80)) ([926a209](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/926a209005f06d842c5bbfb83f4daa4c9410ddb5))
* make it so the harvester container is manually triggered instead of starting with `docker compose up`. It is not a service, its a script that takes arguments (which are currently missing from the compose). Added instruction to run the harvester container in the readme ([112cd83](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/112cd83be0108e9063a91cd4ed8af02d3f3a3ae6))
* update frontend artifact pruning to include additional file types ([49532b6](https://github.com/EOSC-Data-Commons/metadata-warehouse/commit/49532b674b4d2a93f656d97741167871390a17ba))
