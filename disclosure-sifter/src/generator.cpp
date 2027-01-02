#include "disclosure/generator.hpp"

#include <algorithm>
#include <array>
#include <random>
#include <string_view>
#include <vector>

#include "disclosure/text.hpp"
#include "disclosure/uk_time.hpp"

namespace disclosure {
namespace {

struct Person {
    std::string_view name;
    std::string_view address;
    bool custodian;  ///< Whether this mailbox was collected.
    bool solicitor;
};

constexpr std::array kPeople{
    Person{"Moira Keddle", "moira.keddle@hartwelldock.example", true, false},
    Person{"Tunde Afolayan", "tunde.afolayan@hartwelldock.example", true, false},
    Person{"Piers Wragby", "piers.wragby@hartwelldock.example", true, false},
    Person{"Sunita Rao", "sunita.rao@hartwelldock.example", true, false},
    Person{"Gwil Prosser", "gwil.prosser@hartwelldock.example", true, false},
    Person{"Hana Novotna", "hana.novotna@hartwelldock.example", true, false},
    Person{"Colm Devaney", "colm.devaney@stanmarinecivils.example", false, false},
    Person{"Beth Oakshott", "beth.oakshott@stanmarinecivils.example", false, false},
    Person{"Ravi Menon", "ravi.menon@tideworksdesign.example", false, false},
    Person{"Iona Strachan", "iona.strachan@tideworksdesign.example", false, false},
    Person{"Felix Amory", "felix.amory@amorylisle.example", false, true},
    Person{"Judith Lisle", "judith.lisle@amorylisle.example", false, true},
};

constexpr std::array<std::string_view, 32> kThings{"the sheet piles",
                                                   "the tie rods",
                                                   "the capping beam",
                                                   "the drainage run",
                                                   "the grout mix",
                                                   "the crane mats",
                                                   "the dewatering pumps",
                                                   "the concrete cubes",
                                                   "the fender piles",
                                                   "the backfill",
                                                   "the survey pins",
                                                   "the weep holes",
                                                   "the waling beams",
                                                   "the quay surfacing",
                                                   "the cofferdam",
                                                   "the movement monitors",
                                                   "the mooring bollards",
                                                   "the anchor blocks",
                                                   "the rubble layer",
                                                   "the geotextile",
                                                   "the cable ducts",
                                                   "the handrail",
                                                   "the ladder recess",
                                                   "the scour protection",
                                                   "the expansion joints",
                                                   "the reinforcement cage",
                                                   "the formwork",
                                                   "the shear keys",
                                                   "the cathodic protection",
                                                   "the hydrant main",
                                                   "the lighting columns",
                                                   "the interceptor tank"};
constexpr std::array<std::string_view, 24> kPlaces{"bay 1",           "bay 2",
                                                   "bay 3",           "bay 4",
                                                   "bay 5",           "bay 6",
                                                   "bay 7",           "bay 8",
                                                   "the north end",   "the lock gate",
                                                   "the east return", "the slipway",
                                                   "panel 17",        "panel 22",
                                                   "panel 31",        "the pump house",
                                                   "the access ramp", "the old crane base",
                                                   "the fuel berth",  "the south steps",
                                                   "the sluice",      "the ferry pontoon",
                                                   "the dry dock",    "the gatehouse"};
constexpr std::array<std::string_view, 12> kStates{
    "moved by",        "is out of line by", "has settled by", "is short by",
    "was overdug by",  "is leaking at",     "is proud by",    "has corroded by",
    "was set back by", "has opened up by",  "is bowing by",   "was undercut by"};
constexpr std::array<std::string_view, 10> kUnits{"mm",
                                                  "mm over the week",
                                                  "mm since the last survey",
                                                  "mm at low water",
                                                  "mm at mid span",
                                                  "mm on the landward face",
                                                  "mm against the drawing",
                                                  "mm below datum",
                                                  "mm in one tide",
                                                  "mm more than we allowed for"};
constexpr std::array<std::string_view, 12> kAsks{"Please send the revised method statement",
                                                 "Can you confirm who signed off the inspection",
                                                 "We need the calculations checked again",
                                                 "I would like the site diary for that shift",
                                                 "Could you price the remedial work",
                                                 "Please hold the next pour",
                                                 "Let me have the photographs",
                                                 "We should tell the insurers",
                                                 "Please arrange a joint inspection",
                                                 "Can somebody find the test certificates",
                                                 "I want the monitoring moved to daily readings",
                                                 "Please chase the subcontractor"};
constexpr std::array<std::string_view, 7> kWhen{
    "before Monday",        "by the end of the week", "ahead of the progress meeting",
    "before the next tide", "when you get a moment",  "by noon tomorrow",
    "before we invoice"};
constexpr std::array<std::string_view, 8> kShort{"Noted, thanks.",
                                                 "Agreed.",
                                                 "Will do.",
                                                 "Thanks, leave it with me.",
                                                 "Can we speak at four?",
                                                 "That's not what I was told.",
                                                 "Fine by me.",
                                                 "See below."};

constexpr std::string_view kDockNotice =
    "This email and any attachments are confidential and are intended only for the person named "
    "above. If you have received it by mistake please tell the sender and delete it. Hartwell "
    "Dock Estates accepts no liability for changes made after it was sent, or for any virus it "
    "may carry. Registered office: The Old Custom House, Hartwell Dock.";
constexpr std::string_view kContractorNotice =
    "Stanmarine Civils takes health and safety seriously. Please think about the environment "
    "before you print this message. Any opinions are those of the author and do not form part of "
    "a contract unless confirmed in writing by a director of the company.";

struct Quote {
    std::size_t message;
    bool faithful;
};

struct Message {
    std::size_t from = 0;
    std::vector<std::size_t> to;
    std::string subject;
    std::int64_t sent = 0;
    std::string own;     ///< The author's own text.
    std::string quoted;  ///< Everything below it, as their mail program laid it out.
    std::vector<Quote> trail;
    std::vector<std::string> attachments;
    bool deleted = false;
    bool collected = false;
};

class Writer {
  public:
    explicit Writer(std::uint64_t seed) : random_(seed) {}

    /// The standard distributions differ between libraries, so this stays with plain arithmetic.
    std::size_t below(std::size_t limit) { return static_cast<std::size_t>(random_() % limit); }
    bool chance(std::size_t in_a_thousand) { return below(1000) < in_a_thousand; }

    template <typename Options>
    std::string_view pick(const Options& options) {
        return options[below(options.size())];
    }

    std::string sentence() {
        const auto thing = text(kThings);
        const auto place = text(kPlaces);
        switch (below(20)) {
            case 0:
                return "The reading for " + thing + " at " + place + " is " + number(4, 90) +
                       " mm.";
            case 1:
                return capital(thing) + " at " + place + " " + text(kStates) + " " +
                       number(3, 140) + " " + text(kUnits) + ".";
            case 2:
                return text(kAsks) + " for " + thing + " " + text(kWhen) + ".";
            case 3:
                return "Our cost for " + thing + " is now £" + number(2, 98) + "," +
                       number(100, 899) + ", which is " + number(3, 40) + "% over the estimate.";
            case 4:
                return "Item " + number(100, 899) + " on the defects list says " + thing +
                       " near " + place + " did not pass on " + number(1, 27) + " September.";
            case 5:
                return "I walked " + place + " with the foreman and we think " + thing +
                       " will need " + number(2, 30) + " more days.";
            case 6:
                return "Nobody on shift " + number(1, 400) + " can remember seeing " + thing +
                       " delivered to " + place + ".";
            case 7:
                return "The insurer's engineer measured " + number(5, 95) +
                       " mm of movement behind " + thing + ".";
            case 8:
                return "According to drawing " + number(100, 899) + " we should have fixed " +
                       thing + " before closing " + place + ".";
            case 9:
                return "Payment certificate " + number(10, 99) + " leaves out £" + number(2, 98) +
                       "," + number(100, 899) + " for " + thing + ".";
            case 10:
                return "Divers found " + number(2, 60) + " loose bolts under " + place +
                       ", close to " + thing + ".";
            case 11:
                return "We had " + number(3, 70) + " mm of rain overnight, so " + place +
                       " flooded and " + thing + " could not be finished.";
            case 12:
                return "Your letter of " + number(1, 27) + " June blames " + thing +
                       ", but the log for " + place + " shows otherwise.";
            case 13:
                return "Cube test " + number(100, 899) + " reached only " + number(12, 39) +
                       " newtons, which puts " + thing + " in doubt.";
            case 14:
                return "The crane stood idle for " + number(2, 48) + " hours because " + thing +
                       " blocked " + place + ".";
            case 15:
                return "If " + thing + " fails again at " + place + " we lose the berth for " +
                       number(2, 26) + " weeks.";
            case 16:
                return "My note of the meeting records " + number(3, 19) +
                       " objections to moving " + thing + " away from " + place + ".";
            case 17:
                return "Somebody has painted over the crack by " + place + ", and it was " +
                       number(4, 88) + " mm wide on Friday.";
            case 18:
                return "Invoice " + number(1000, 8999) + " charges twice for " + thing + ".";
            default:
                return "The harbour master closed " + place + " at " + number(1, 9) +
                       " o'clock after " + thing + " shifted.";
        }
    }

    std::string paragraphs(std::size_t sentences) {
        std::string out;
        for (std::size_t i = 0; i < sentences; ++i) {
            if (i != 0) out += i % 3 == 0 ? "\n\n" : " ";
            out += sentence();
        }
        return out;
    }

    /// Redrafts a text by replacing some of its sentences' numbers.
    std::string redraft(std::string text, std::size_t changes) {
        for (std::size_t i = 0; i < changes; ++i) change_number(text);
        return text;
    }

    /// Changes one number, or returns false if there is none.
    bool change_number(std::string& text) {
        const auto start = text.find_first_of("0123456789", below(text.size()));
        if (start == std::string::npos) return false;
        auto& digit = text[start];
        digit = digit == '9' ? '1' : static_cast<char>(digit + 1);
        return true;
    }

    std::string number(std::size_t low, std::size_t high) {
        return std::to_string(low + below(high - low + 1));
    }

  private:
    template <typename Options>
    std::string text(const Options& options) {
        return std::string{pick(options)};
    }
    static std::string capital(std::string word) {
        if (word.front() == 't') word.front() = 'T';
        return word;
    }

    std::mt19937_64 random_;
};

/// Wraps long lines as a mail program does, repeating any ">" marks on the new line.
std::string wrap(std::string_view text, std::size_t width) {
    std::string out;
    while (!text.empty()) {
        const auto end = text.find('\n');
        auto line = text.substr(0, end);
        const auto marks_end = line.find_first_not_of("> ");
        const auto marks = line.substr(0, marks_end == std::string_view::npos ? 0 : marks_end);
        while (line.size() > width) {
            const auto space = line.rfind(' ', width);
            if (space == std::string_view::npos || space <= marks.size()) break;
            out += line.substr(0, space);
            out += '\n';
            out += marks;
            line.remove_prefix(space + 1);
            if (marks.size() + line.size() <= width) break;
        }
        out += line;
        out += '\n';
        if (end == std::string_view::npos) break;
        text.remove_prefix(end + 1);
    }
    return out;
}

std::string mark(std::string_view text) {
    std::string out;
    while (!text.empty()) {
        const auto end = text.find('\n');
        out += "> ";
        out += text.substr(0, end);
        out += '\n';
        if (end == std::string_view::npos) break;
        text.remove_prefix(end + 1);
    }
    return out;
}

std::string swap_apostrophes(std::string text) {
    for (auto at = text.find('\''); at != std::string::npos; at = text.find('\'', at)) {
        text.replace(at, 1, "\xE2\x80\x99");
    }
    return text;
}

class Dispute {
  public:
    explicit Dispute(std::uint64_t seed) : write_(seed) {}

    GeneratedCorpus build(std::size_t documents) {
        std::size_t expected = 0;
        while (expected < documents) {
            const auto before = messages_.size();
            switch (write_.below(10)) {
                case 0:
                    weekly_reports();
                    break;
                case 1:
                    drafts();
                    break;
                default:
                    conversation();
            }
            for (auto m = before; m < messages_.size(); ++m) expected += collect(m);
        }
        record_truth();
        // Mailboxes were collected one after another, so copies end up far apart.
        std::ranges::stable_sort(out_.documents, {}, &Document::custodian);
        if (out_.documents.size() > documents) trim_to(documents);
        for (std::size_t i = 0; i < out_.documents.size(); ++i) {
            auto digits = std::to_string(i + 1);
            digits.insert(0, 7 - std::min<std::size_t>(7, digits.size()), '0');
            out_.documents[i].id = "HD-" + digits;
        }
        return std::move(out_);
    }

  private:
    std::string signed_text(std::size_t author, std::string text) {
        const auto& person = kPeople[author];
        text += "\n\n";
        text += person.name;
        text += '\n';
        if (person.address.ends_with("hartwelldock.example")) text += kDockNotice;
        if (person.address.ends_with("stanmarinecivils.example")) text += kContractorNotice;
        return text;
    }

    std::int64_t next_time() {
        clock_ += 60 + static_cast<std::int64_t>(write_.below(5400));
        if (clock_ > kLastDay) clock_ = kFirstDay + static_cast<std::int64_t>(write_.below(86400));
        return clock_;
    }

    std::string attachment() { return "sha1-" + std::to_string(hash_bytes("file", ++files_)); }

    std::vector<std::size_t> others(std::size_t author, std::size_t how_many) {
        std::vector<std::size_t> out;
        while (out.size() < how_many) {
            const auto person = write_.below(kPeople.size() - 2);  // solicitors join on purpose
            if (person != author && std::ranges::find(out, person) == out.end()) {
                out.push_back(person);
            }
        }
        return out;
    }

    void weekly_reports() {
        const std::size_t author = write_.below(6);
        const auto to = others(author, 2);
        auto text = write_.paragraphs(9);
        const auto weeks = 3 + write_.below(6);
        for (std::size_t week = 0; week < weeks; ++week) {
            Message m;
            m.from = author;
            m.to = to;
            m.subject = "Weekly report";
            m.sent = next_time();
            m.own = signed_text(author, "Report number " + write_.number(1, 400) + ".\n\n" + text);
            messages_.push_back(std::move(m));
            text = write_.redraft(text, 1 + write_.below(3));
        }
    }

    void drafts() {
        const std::size_t author = write_.below(6);
        const auto to = others(author, 1 + write_.below(3));
        auto text = write_.paragraphs(6 + write_.below(6));
        const auto versions = 2 + write_.below(3);
        for (std::size_t v = 0; v < versions; ++v) {
            Message m;
            m.from = author;
            m.to = to;
            m.subject = "Draft letter to Stanmarine";
            m.sent = next_time();
            m.own = signed_text(author, text);
            if (write_.chance(300)) m.attachments.push_back(attachment());
            messages_.push_back(std::move(m));
            text = write_.redraft(text, 1);
            if (write_.chance(500)) text += " " + write_.sentence();
        }
    }

    void conversation() {
        const auto author = write_.below(kPeople.size() - 2);
        auto group = others(author, 1 + write_.below(3));
        if (write_.chance(150)) group.push_back(kPeople.size() - 1 - write_.below(2));
        group.push_back(author);

        Message first;
        first.from = author;
        first.to.assign(group.begin(), group.end() - 1);
        first.subject =
            "Item " + write_.number(100, 899) + ": " + std::string{write_.pick(kThings)};
        first.sent = next_time();
        first.own = signed_text(author, write_.paragraphs(2 + write_.below(6)));
        if (write_.chance(200)) first.attachments.push_back(attachment());
        messages_.push_back(std::move(first));

        auto parent = messages_.size() - 1;
        const auto replies = write_.below(7);
        for (std::size_t i = 0; i < replies; ++i) {
            const auto from = group[write_.below(group.size())];
            if (from == messages_[parent].from) continue;
            messages_.push_back(reply(parent, from, group));
            // Most people answer the newest email. Some answer an older one, and the thread forks.
            if (!write_.chance(120)) parent = messages_.size() - 1;
        }
    }

    Message reply(std::size_t parent_index, std::size_t from,
                  const std::vector<std::size_t>& group) {
        Message m;
        const auto& parent = messages_[parent_index];
        m.from = from;
        for (const auto person : group) {
            if (person != from) m.to.push_back(person);
        }
        m.subject = parent.subject.starts_with("RE: ") ? parent.subject : "RE: " + parent.subject;
        m.sent = next_time();
        const auto said = write_.chance(300) ? std::string{write_.pick(kShort)}
                                             : write_.paragraphs(1 + write_.below(4));
        m.own = signed_text(from, said);

        auto original = parent.own;
        const bool misquote = write_.chance(8) && write_.change_number(original);
        m.trail.push_back({parent_index, !misquote});
        m.trail.insert(m.trail.end(), parent.trail.begin(), parent.trail.end());

        auto below = wrap(original + "\n\n" + parent.quoted, 72);
        if (write_.chance(300)) below = swap_apostrophes(std::move(below));
        const auto& person = kPeople[parent.from];
        const auto shown = parent.sent + uk_offset(parent.sent);
        const auto sender = std::string{person.name} + " <" + std::string{person.address} + ">";
        if (from % 2 == 0) {
            m.quoted = wrap("On " + format_clock(shown, true) + ", " + sender + " wrote:", 72);
            auto marked = mark(below);
            if (write_.chance(80)) {  // answers one point between the quoted lines
                const auto line = marked.find('\n') + 1;
                marked.insert(line, "\n" + write_.sentence() + "\n\n");
            }
            m.quoted += marked;
        } else {
            m.quoted = "-----Original Message-----\nFrom: " + sender +
                       "\nSent: " + format_clock(shown, false) + "\nSubject: " + parent.subject +
                       "\n\n" + below;
        }
        if (write_.chance(60)) m.attachments = parent.attachments;  // forwarded with its files
        return m;
    }

    std::size_t collect(std::size_t index) {
        auto& m = messages_[index];
        m.deleted = write_.chance(25);
        if (m.deleted) return 0;
        auto people = m.to;
        people.push_back(m.from);
        const bool legal = std::ranges::any_of(people, [](auto p) { return kPeople[p].solicitor; });
        std::size_t copies = 0;
        for (const auto person : people) {
            if (!kPeople[person].custodian || write_.chance(150)) continue;
            Document doc;
            doc.custodian = kPeople[person].name;
            doc.from = std::string{kPeople[m.from].name} + " <" +
                       std::string{kPeople[m.from].address} + ">";
            for (const auto to : m.to) doc.to.emplace_back(kPeople[to].address);
            doc.subject = m.subject;
            doc.sent = m.sent;
            doc.attachments = m.attachments;
            if (legal) {
                doc.coding = write_.chance(30) ? "disclose" : "privileged";
            } else if (write_.chance(250)) {
                doc.coding = "disclose";
            }
            doc.body = m.own + "\n\n" + m.quoted;
            out_.documents.push_back(std::move(doc));
            ++copies;
        }
        m.collected = copies > 0;
        return copies;
    }

    /// Cuts the collection to size, then works the truth out again for what is left.
    void trim_to(std::size_t documents) {
        out_.documents.resize(documents);
        std::set<PlantedTruth::Message> left;
        for (const auto& doc : out_.documents) {
            left.emplace(normalise_address(doc.from), doc.sent);
        }
        for (auto& m : messages_) m.collected = left.contains(key(m));
        out_.truth = {};
        record_truth();
    }

    static PlantedTruth::Message key(const Message& m) {
        return {std::string{kPeople[m.from].address}, m.sent};
    }

    void record_truth() {
        auto& truth = out_.truth;
        std::size_t distinct = 0;
        for (const auto& m : messages_) {
            if (!m.collected) continue;
            ++distinct;
            for (const auto& quote : m.trail) {
                const auto& inner = messages_[quote.message];
                if (!inner.collected) truth.missing.insert(key(inner));
                if (inner.collected && !quote.faithful) truth.altered.insert(key(inner));
                // Everything below a quoted email is copied with it, so only this copy of the
                // email itself can be wrong.
                if (!inner.collected || !quote.faithful) continue;
                const bool files = std::ranges::all_of(inner.attachments, [&](const auto& file) {
                    return std::ranges::find(m.attachments, file) != m.attachments.end();
                });
                if (files) truth.repeated.insert(key(inner));
            }
        }
        for (const auto& m : messages_) {
            if (m.collected && !truth.repeated.contains(key(m))) truth.not_repeated.insert(key(m));
        }
        truth.copies = out_.documents.size() - distinct;
    }

    static constexpr std::int64_t kFirstDay = 1709280000;  // 1 March 2024
    static constexpr std::int64_t kLastDay = 1861920000;   // 1 January 2029

    Writer write_;
    std::int64_t clock_ = kFirstDay;
    std::uint64_t files_ = 0;
    std::vector<Message> messages_;
    GeneratedCorpus out_;
};

}  // namespace

GeneratedCorpus generate_corpus(std::size_t documents, std::uint64_t seed) {
    return Dispute{seed}.build(documents);
}

}  // namespace disclosure
