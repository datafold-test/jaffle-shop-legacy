-- Subfolder is a business domain, not a source system.
select * from {{ source('marketing', 'campaigns') }}
