create table companies(id serial primary key,name text not null,workspace integer not null default 0, recipient text);
insert into companies(name) values ('SupplyMind');
alter table users add column company integer not null default 1 references companies;
create sequence dataset_id;
create table activations(workspace integer primary key,company integer references companies,actor text,activated timestamptz default now(),rows integer,source_digest text);
create table mail_queue(id bigserial primary key, company integer references companies, workspace integer, recipient text, body text,status text default 'Queued',created timestamptz default now());
