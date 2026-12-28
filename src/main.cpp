#include <charconv>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>
#include <string_view>
#include <unordered_map>
#include <vector>

namespace {
using Page = std::uint32_t;
using Trace = std::vector<Page>;
constexpr auto never = std::numeric_limits<std::size_t>::max();

Page number(std::string_view text) {
    Page value = 0;
    const auto end = text.data() + text.size();
    const auto parsed = std::from_chars(text.data(), end, value);
    if (parsed.ec != std::errc{} || parsed.ptr != end) {
        throw std::runtime_error("expected an unsigned 32-bit decimal integer");
    }
    return value;
}

Trace read_trace(const std::string& path) {
    std::ifstream input(path);
    if (!input) {
        throw std::runtime_error("cannot open trace: " + path);
    }
    Trace pages;
    std::string token;
    while (input >> token) {
        if (pages.size() == 1'000'000) {
            throw std::runtime_error("trace exceeds 1000000 references");
        }
        try {
            pages.push_back(number(token));
        } catch (const std::runtime_error& e) {
            throw std::runtime_error("reference " + std::to_string(pages.size() + 1)
                                     + ": " + e.what());
        }
    }
    if (input.bad() || pages.empty()) {
        throw std::runtime_error("empty or unreadable trace");
    }
    return pages;
}

// Store the next occurrence of each reference for the offline baseline.
std::vector<std::size_t> next_uses(const Trace& pages) {
    std::unordered_map<Page, std::size_t> last;
    std::vector<std::size_t> next(pages.size(), never);
    for (auto i = pages.size(); i > 0; --i) {
        const auto pos = i - 1;
        auto [entry, fresh] = last.emplace(pages[pos], pos);
        if (!fresh) {
            next[pos] = entry->second;
            entry->second = pos;
        }
    }
    return next;
}

enum class Policy { fifo, lru, clock, opt };
struct Algorithm {
    Policy policy;
    const char* name;
};
constexpr Algorithm algorithms[] = {
    {Policy::fifo, "FIFO"}, {Policy::lru, "LRU"},
    {Policy::clock, "CLOCK"}, {Policy::opt, "OPT"}
};

struct Frame {
    Page page;
    std::size_t last;
    std::size_t next;
    bool referenced;
};

struct Event {
    std::size_t slot;
    bool fault;
    bool evicted;
    Page old;
};

class Memory {
    std::vector<Frame> slots_;
    std::size_t capacity_;
    std::size_t hand_ = 0;
    Policy policy_;

    std::size_t advance() {
        const auto old = hand_;
        hand_ = (hand_ + 1) % capacity_;
        return old;
    }

    // Only called when every slot is occupied.
    std::size_t victim() {
        if (policy_ == Policy::fifo) {
            return advance();
        }
        if (policy_ == Policy::clock) {
            while (slots_[hand_].referenced) {
                slots_[hand_].referenced = false;
                advance();
            }
            return advance();
        }
        std::size_t best = 0;
        for (std::size_t i = 1; i < capacity_; ++i) {
            if (policy_ == Policy::lru ? slots_[i].last < slots_[best].last
                                       : slots_[i].next > slots_[best].next) {
                best = i;
            }
        }
        return best;
    }

public:
    Memory(std::size_t capacity, Policy policy) : capacity_(capacity), policy_(policy) {
        slots_.reserve(capacity);
    }

    Event access(Page page, std::size_t time, std::size_t next) {
        const Frame updated{page, time, next, true};
        for (std::size_t i = 0; i < slots_.size(); ++i) {
            if (slots_[i].page == page) {
                slots_[i] = updated;
                return {i, false, false, 0};
            }
        }
        if (slots_.size() < capacity_) {
            slots_.push_back(updated);
            return {slots_.size() - 1, true, false, 0};
        }
        const auto i = victim();
        const auto old = slots_[i].page;
        slots_[i] = updated;
        return {i, true, true, old};
    }
};

void simulate(const Trace& pages, std::size_t capacity, bool steps) {
    const auto next = next_uses(pages);
    std::cout << (steps ? "policy,step,page,slot,fault,evicted\n"
                        : "policy,frames,references,hits,faults,evictions\n");
    for (const auto& algorithm : algorithms) {
        Memory memory(capacity, algorithm.policy);
        std::size_t faults = 0;
        std::size_t evictions = 0;
        for (std::size_t i = 0; i < pages.size(); ++i) {
            const auto event = memory.access(pages[i], i, next[i]);
            faults += event.fault;
            evictions += event.evicted;
            if (steps) {
                std::cout << algorithm.name << ',' << i + 1 << ',' << pages[i] << ','
                          << event.slot << ',' << event.fault << ',';
                if (event.evicted) {
                    std::cout << event.old;
                }
                std::cout << '\n';
            }
        }
        if (!steps) {
            std::cout << algorithm.name << ',' << capacity << ',' << pages.size() << ','
                      << pages.size() - faults << ',' << faults << ',' << evictions << '\n';
        }
    }
}
}  // namespace

int main(int argc, char** argv) {
    std::ios::sync_with_stdio(false);
    try {
        if (argc < 3 || argc > 4 || (argc == 4 && std::string_view(argv[3]) != "--steps")) {
            throw std::runtime_error("usage: pagelab TRACE FRAMES [--steps]");
        }
        const auto capacity = number(argv[2]);
        if (capacity < 1 || capacity > 256) {
            throw std::runtime_error("frames must be in 1..256");
        }
        simulate(read_trace(argv[1]), capacity, argc == 4);
        std::cout.flush();
        if (!std::cout) {
            throw std::runtime_error("output failed");
        }
    } catch (const std::exception& error) {
        std::cerr << "pagelab: " << error.what() << '\n';
        return 1;
    }
    return 0;
}
