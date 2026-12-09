CREATE VIEW public_gallery_cards AS
    SELECT c.generation,c.accession,c.room,c.title,c.labels,c.source
    FROM card c JOIN active_gallery a ON a.id=c.generation;
CREATE VIEW active_room_coverage AS
    SELECT r.wing,r.code,count(c.accession) AS potential_cards
    FROM room r LEFT JOIN public_gallery_cards c ON c.room=r.code
    GROUP BY r.wing,r.code;
CREATE INDEX gallery_title_lookup ON card(generation,room,title);
CREATE INDEX posting_term_weight ON posting(generation,term,weight DESC);
CREATE VIEW indexed_word_totals AS
    SELECT p.generation,p.term,count(*) AS object_count,sum(p.weight) AS combined_weight
    FROM posting p
    GROUP BY p.generation,p.term;
