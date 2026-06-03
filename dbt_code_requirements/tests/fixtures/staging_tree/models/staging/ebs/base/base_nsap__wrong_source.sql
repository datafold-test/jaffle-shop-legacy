-- Base file inside ebs/base/ but its filename source is nsap.
select * from {{ source('nsap', 'foo') }}
