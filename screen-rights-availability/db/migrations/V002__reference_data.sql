insert into media (parent_id, code, media_name) values (null, 'ALLMEDIA', 'All media');
insert into media (parent_id, code, media_name)
select
    media_id_of('ALLMEDIA') as parent_id,
    v.code,
    v.media_name
from (
    values
    ('CINEMA', 'Cinema'),
    ('AIRLINE', 'Airlines and ships'),
    ('HOME', 'Home entertainment'),
    ('SUBSCRIPTION', 'Subscription services'),
    ('FREE', 'Free to the viewer')
) as v (code, media_name);
insert into media (parent_id, code, media_name)
select
    media_id_of(v.parent_code) as parent_id,
    v.code,
    v.media_name
from (
    values
    ('HOME', 'TVOD', 'Rent or buy online'),
    ('HOME', 'DISC', 'DVD and Blu-ray'),
    ('SUBSCRIPTION', 'SVOD', 'Subscription streaming'),
    ('SUBSCRIPTION', 'PAYTV', 'Pay television'),
    ('FREE', 'AVOD', 'Streaming with adverts'),
    ('FREE', 'FREETV', 'Free television')
) as v (parent_code, code, media_name);

insert into territory (parent_id, code, territory_name) values (null, 'WORLD', 'World');
insert into territory (parent_id, code, territory_name)
select
    territory_id_of('WORLD') as parent_id,
    v.code,
    v.territory_name
from (
    values
    ('UKIRELAND', 'UK and Ireland'),
    ('EUROPE', 'Continental Europe'),
    ('NORTHAMERICA', 'North America'),
    ('LATAM', 'Latin America'),
    ('ASIAPACIFIC', 'Asia Pacific'),
    ('MEA', 'Middle East and Africa')
) as v (code, territory_name);
insert into territory (parent_id, code, territory_name)
select
    territory_id_of('EUROPE') as parent_id,
    v.code,
    v.territory_name
from (
    values
    ('NORDICS', 'Nordics'),
    ('BENELUX', 'Benelux'),
    ('DACH', 'German-speaking Europe'),
    ('IBERIA', 'Iberia'),
    ('CEE', 'Central and Eastern Europe')
) as v (code, territory_name);
insert into territory (parent_id, code, territory_name, time_zone)
select
    territory_id_of(v.parent_code) as parent_id,
    v.code,
    v.territory_name,
    v.time_zone
from (
    values
    ('UKIRELAND', 'GB', 'United Kingdom', 'Europe/London'),
    ('UKIRELAND', 'IE', 'Ireland', 'Europe/Dublin'),
    ('EUROPE', 'FR', 'France', 'Europe/Paris'),
    ('EUROPE', 'IT', 'Italy', 'Europe/Rome'),
    ('EUROPE', 'GR', 'Greece', 'Europe/Athens'),
    ('NORDICS', 'SE', 'Sweden', 'Europe/Stockholm'),
    ('NORDICS', 'NO', 'Norway', 'Europe/Oslo'),
    ('NORDICS', 'DK', 'Denmark', 'Europe/Copenhagen'),
    ('NORDICS', 'FI', 'Finland', 'Europe/Helsinki'),
    ('NORDICS', 'IS', 'Iceland', 'Atlantic/Reykjavik'),
    ('BENELUX', 'NL', 'Netherlands', 'Europe/Amsterdam'),
    ('BENELUX', 'BE', 'Belgium', 'Europe/Brussels'),
    ('BENELUX', 'LU', 'Luxembourg', 'Europe/Luxembourg'),
    ('DACH', 'DE', 'Germany', 'Europe/Berlin'),
    ('DACH', 'AT', 'Austria', 'Europe/Vienna'),
    ('DACH', 'CH', 'Switzerland', 'Europe/Zurich'),
    ('IBERIA', 'ES', 'Spain', 'Europe/Madrid'),
    ('IBERIA', 'PT', 'Portugal', 'Europe/Lisbon'),
    ('CEE', 'PL', 'Poland', 'Europe/Warsaw'),
    ('CEE', 'CZ', 'Czechia', 'Europe/Prague'),
    ('CEE', 'HU', 'Hungary', 'Europe/Budapest'),
    ('CEE', 'RO', 'Romania', 'Europe/Bucharest'),
    ('NORTHAMERICA', 'US', 'United States', 'America/New_York'),
    ('NORTHAMERICA', 'CA', 'Canada', 'America/Toronto'),
    ('LATAM', 'MX', 'Mexico', 'America/Mexico_City'),
    ('LATAM', 'BR', 'Brazil', 'America/Sao_Paulo'),
    ('LATAM', 'AR', 'Argentina', 'America/Argentina/Buenos_Aires'),
    ('LATAM', 'CL', 'Chile', 'America/Santiago'),
    ('ASIAPACIFIC', 'AU', 'Australia', 'Australia/Sydney'),
    ('ASIAPACIFIC', 'NZ', 'New Zealand', 'Pacific/Auckland'),
    ('ASIAPACIFIC', 'JP', 'Japan', 'Asia/Tokyo'),
    ('ASIAPACIFIC', 'KR', 'South Korea', 'Asia/Seoul'),
    ('ASIAPACIFIC', 'IN', 'India', 'Asia/Kolkata'),
    ('ASIAPACIFIC', 'SG', 'Singapore', 'Asia/Singapore'),
    ('MEA', 'ZA', 'South Africa', 'Africa/Johannesburg'),
    ('MEA', 'AE', 'United Arab Emirates', 'Asia/Dubai'),
    ('MEA', 'IL', 'Israel', 'Asia/Jerusalem'),
    ('MEA', 'EG', 'Egypt', 'Africa/Cairo')
) as v (parent_code, code, territory_name, time_zone);
